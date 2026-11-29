"""Phase 1: email verification with 6-digit codes."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.models import EmailOTP, User
from app.models._common import utcnow
from app.services.email import console_outbox
from tests.conftest import latest_code, register

BODY = {"password": "password123", "full_name": "New Patient", "consent_data_processing": True}


def _signup(client, email="new@example.com"):
    r = client.post("/api/auth/register", json={"email": email, **BODY})
    assert r.status_code == 201, r.text
    return r.json()


def _verify(client, email, code):
    return client.post("/api/auth/verify-email", json={"email": email, "code": code})


@pytest.fixture()
def no_cooldown(monkeypatch):
    monkeypatch.setattr(get_settings(), "otp_resend_cooldown_seconds", 0)


def _expire_cooldown(email):
    """Make the newest code look 2 minutes old so a new one may be requested."""
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        for otp in user.email_otps:
            otp.created_at = otp.created_at - timedelta(minutes=2)
        db.commit()


def test_registration_requires_verification_before_login(client):
    out = _signup(client)
    assert out["verification_required"] is True and out["email_sent"] is True
    assert "access_token" not in out
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "new@example.com"))
        assert user.email_verified_at is None
        otp = user.email_otps[0]
        assert len(otp.code_hash) == 64 and latest_code("new@example.com") not in otp.code_hash  # only a hash is stored

    r = client.post("/api/auth/login", json={"email": "new@example.com", "password": "password123"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "email_not_verified"

    r = _verify(client, "new@example.com", latest_code("new@example.com"))
    assert r.status_code == 200, r.text
    assert r.json()["user"]["email_verified"] is True
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=h).json()["email_verified"] is True
    assert client.post("/api/auth/login", json={"email": "new@example.com", "password": "password123"}).status_code == 200


def test_wrong_password_never_reveals_verification_state(client):
    _signup(client)
    r = client.post("/api/auth/login", json={"email": "new@example.com", "password": "wrong-pass"})
    assert r.status_code == 401


def test_code_is_single_use(client):
    _signup(client)
    code = latest_code("new@example.com")
    assert _verify(client, "new@example.com", code).status_code == 200
    r = _verify(client, "new@example.com", code)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "already_verified"


def test_wrong_codes_lock_after_max_attempts(client):
    _signup(client)
    code = latest_code("new@example.com")
    wrong = "000000" if code != "000000" else "111111"
    for i in range(4):
        r = _verify(client, "new@example.com", wrong)
        assert r.status_code == 400 and r.json()["detail"]["code"] == "otp_invalid"
        assert f"{4 - i} attempt" in r.json()["detail"]["message"]
    r = _verify(client, "new@example.com", wrong)
    assert r.status_code == 429 and r.json()["detail"]["code"] == "otp_locked"
    # even the correct code no longer works; a new one must be requested
    assert _verify(client, "new@example.com", code).json()["detail"]["code"] == "otp_locked"


def test_expired_code_rejected(client):
    _signup(client)
    with SessionLocal() as db:
        otp = db.scalar(select(EmailOTP))
        otp.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    r = _verify(client, "new@example.com", latest_code("new@example.com"))
    assert r.status_code == 400 and r.json()["detail"]["code"] == "otp_expired"


def test_resend_cooldown_and_only_newest_code_works(client):
    _signup(client)
    old = latest_code("new@example.com")
    r = client.post("/api/auth/resend-verification", json={"email": "new@example.com"})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "otp_cooldown"

    _expire_cooldown("new@example.com")
    assert client.post("/api/auth/resend-verification", json={"email": "new@example.com"}).status_code == 200
    new = latest_code("new@example.com")
    if new != old:  # (1-in-a-million chance the random codes coincide)
        assert _verify(client, "new@example.com", old).status_code == 400
    assert _verify(client, "new@example.com", new).status_code == 200


def test_hourly_code_limit(client, no_cooldown):
    _signup(client)  # code 1
    for _ in range(get_settings().otp_max_per_hour - 1):
        assert client.post("/api/auth/resend-verification", json={"email": "new@example.com"}).status_code == 200
    r = client.post("/api/auth/resend-verification", json={"email": "new@example.com"})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "otp_rate_limited"


def test_resend_for_unknown_or_verified_email_is_generic(client):
    register(client, "done@example.com")
    last_before = console_outbox[-1]
    for email in ("nobody@example.com", "done@example.com"):
        r = client.post("/api/auth/resend-verification", json={"email": email})
        assert r.status_code == 200 and "If an unverified account exists" in r.json()["message"]
    assert console_outbox[-1] is last_before  # nothing was sent


def test_login_of_unverified_account_sends_a_code(client):
    _signup(client)
    _expire_cooldown("new@example.com")
    previous_last = console_outbox[-1]
    r = client.post("/api/auth/login", json={"email": "new@example.com", "password": "password123"})
    assert r.status_code == 403 and r.json()["detail"]["email_sent"] is True
    assert console_outbox[-1] is not previous_last and console_outbox[-1].to == "new@example.com"
    sent_by_login = console_outbox[-1]
    # within the cooldown, logging in again does not send another email, but the previous code still works
    r = client.post("/api/auth/login", json={"email": "new@example.com", "password": "password123"})
    assert r.status_code == 403 and r.json()["detail"]["email_sent"] is False
    assert console_outbox[-1] is sent_by_login  # no new email
    assert _verify(client, "new@example.com", latest_code("new@example.com")).status_code == 200


def test_existing_token_of_unverified_account_is_rejected(client):
    from app.auth.security import create_access_token

    _signup(client)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "new@example.com"))
        token = create_access_token(user.id, user.role.value)  # e.g. a token issued before verification existed
    r = client.get("/api/patients/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "email_not_verified"


def test_admin_created_staff_must_verify_email_on_first_login(client):
    from tests.test_doctors import _admin

    ah = _admin(client)
    r = client.post("/api/admin/users", headers=ah, json={
        "email": "dr.staff@example.com", "password": "password123", "full_name": "Dr. Staff", "role": "doctor",
        "specialty_code": "general_medicine"})
    assert r.status_code == 201 and r.json()["email_verified"] is False
    r = client.post("/api/auth/login", json={"email": "dr.staff@example.com", "password": "password123"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "email_not_verified"
    assert _verify(client, "dr.staff@example.com", latest_code("dr.staff@example.com")).status_code == 200


def test_failed_email_delivery_keeps_the_account_and_allows_resend(client, monkeypatch):
    import app.services.otp as otp
    from app.services.email import EmailDeliveryError

    def broken(*a, **k):
        raise EmailDeliveryError("SMTP delivery failed: ConnectionRefusedError")

    monkeypatch.setattr(otp, "send_email", broken)
    out = _signup(client)
    assert out["email_sent"] is False and "could not be sent" in out["message"]
    monkeypatch.undo()
    _expire_cooldown("new@example.com")
    assert client.post("/api/auth/resend-verification", json={"email": "new@example.com"}).status_code == 200
    assert _verify(client, "new@example.com", latest_code("new@example.com")).status_code == 200


def test_smtp_backend_uses_configured_server(monkeypatch):
    import smtplib

    from app.services import email

    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context):
            calls.append(("starttls",))

        def login(self, user, password):
            calls.append(("login", user))

        def send_message(self, msg):
            calls.append(("send", msg["To"], msg["Subject"]))

    s = get_settings()
    for k, v in {"email_backend": "smtp", "smtp_host": "smtp.example.org", "smtp_port": 587,
                 "smtp_username": "mailer", "smtp_password": "x", "smtp_use_tls": True, "smtp_use_ssl": False}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    email.send_email("p@example.com", "Your AIRA verification code", "code is: 123456")
    assert calls == [("connect", "smtp.example.org", 587), ("starttls",), ("login", "mailer"),
                     ("send", "p@example.com", "Your AIRA verification code")]

    monkeypatch.setattr(s, "smtp_host", "")
    with pytest.raises(email.EmailDeliveryError):
        email.send_email("p@example.com", "x", "y")


def test_migration_grandfathers_only_listed_demo_accounts(tmp_path):
    """0005 must mark ONLY the explicit demo accounts verified; every other existing account stays unverified."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    from app.database import BACKEND_DIR

    url = f"sqlite:///{tmp_path}/mig.db"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "0004")
    eng = create_engine(url)
    rows = [("priya@aira.demo", "patient"), ("Doctor@AIRA.demo", "doctor"), ("admin@aira.demo", "admin"),
            ("real.patient@gmail.com", "patient"), ("dr.someone@hospital.org", "doctor"),
            ("impostor@aira.demo", "doctor"), ("priya@aira.demo.evil.com", "patient")]
    with eng.begin() as c:
        for email, role in rows:
            c.execute(text("INSERT INTO users (email, password_hash, full_name, role, is_active, created_at) "
                           "VALUES (:e, 'x', 'n', :r, 1, '2026-01-01 00:00:00')"), {"e": email, "r": role})
    command.upgrade(cfg, "0005")
    with eng.connect() as c:
        verified = {e for e, v in c.execute(text("SELECT email, email_verified_at FROM users")) if v is not None}
    assert verified == {"priya@aira.demo", "Doctor@AIRA.demo", "admin@aira.demo"}
    command.downgrade(cfg, "0004")  # downgrade path works too
