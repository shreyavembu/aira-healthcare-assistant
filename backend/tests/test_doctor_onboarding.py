"""Doctor registration, credential documents, admin review and notifications (Phases 2 and 3)."""
import hashlib
import os
import stat
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.database import SessionLocal
from app.models import AuditLog, Doctor, DoctorApplication, DoctorDocument, User
from app.services.email import console_outbox
from tests.conftest import latest_code, register
from tests.doctor_helpers import JPG, PDF, PNG, register_doctor, verified_doctor
from tests.test_doctors import _admin


def _count(model, *where):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def _doc_files():
    root = Path(get_settings().doctor_document_dir)
    return [p for p in root.rglob("*") if p.is_file()] if root.exists() else []


def _emails_to(addr):
    return [m for m in console_outbox if m.to == addr]


# ------------------------------------------------------------------ registration
def test_doctor_registration_creates_pending_application(client):
    r = register_doctor(client)
    assert r.status_code == 201, r.text
    assert r.json()["verification_required"] is True and "access_token" not in r.json()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "dr.kavya@example.com"))
        app = user.doctor_application
        assert user.role.value == "doctor" and user.email_verified_at is None and user.patient is None
        assert app.status == "pending" and app.registration_number == "MMC/2015/12345" and app.years_experience == 9
        assert app.medical_council == "Maharashtra Medical Council" and app.specialty.code == "general_medicine"
        assert [e.action for e in app.events] == ["submitted"]
        assert sorted(d.doc_type for d in app.documents) == ["degree_certificate", "registration_certificate"]
        reg = next(d for d in app.documents if d.doc_type == "registration_certificate")
        assert reg.sha256 == hashlib.sha256(PDF).hexdigest() and reg.content_type == "application/pdf"
        assert reg.stored_filename != "registration.pdf"  # random name on disk
        # the directory entry exists but is hidden from patients until approval
        assert db.scalar(select(Doctor).where(Doctor.user_id == user.id)).verification_status == "unverified"
    files = _doc_files()
    assert len(files) == 2
    for f in files:  # private storage, separate from patients' AI-readable report uploads
        assert Path(get_settings().doctor_document_dir) in f.parents
        assert Path(get_settings().upload_dir) not in f.parents
        assert stat.S_IMODE(os.stat(f).st_mode) == 0o600


def test_doctor_must_verify_email_and_gets_receipt(client):
    register_doctor(client)
    r = client.post("/api/auth/login", json={"email": "dr.kavya@example.com", "password": "password123", "portal": "doctor"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "email_not_verified"
    r = client.post("/api/auth/verify-email", json={"email": "dr.kavya@example.com", "code": latest_code("dr.kavya@example.com")})
    assert r.status_code == 200
    assert r.json()["user"]["doctor_status"] == "pending"
    assert any("has been received" in m.subject for m in _emails_to("dr.kavya@example.com"))


@pytest.mark.parametrize("override,status,text", [
    ({"registration_number": None}, 422, None),
    ({"medical_council": None}, 422, None),
    ({"qualifications": None}, 422, None),
    ({"phone": None}, 422, None),
    ({"specialty_code": None}, 422, None),
    ({"years_experience": None}, 422, None),
    ({"declaration": "false"}, 422, "accurate"),
    ({"registration_number": "12"}, 422, "registration number"),
    ({"registration_number": "AB 12;DROP"}, 422, "registration number"),
    ({"phone": "call me"}, 422, "phone"),
    ({"years_experience": "99"}, 422, None),
    ({"specialty_code": "astrology"}, 422, "specialisation"),
    ({"medical_council": "  "}, 422, "council"),
    ({"email": "not-an-email"}, 422, "email"),
    ({"password": "short"}, 422, None),
])
def test_doctor_registration_validation(client, override, status, text):
    email = override.pop("email", "dr.v@example.com")
    r = register_doctor(client, email, **override)
    assert r.status_code == status, r.text
    if text:
        assert text in str(r.json()["detail"]).lower()
    assert _count(User) == 0 and _count(DoctorApplication) == 0 and _doc_files() == []


@pytest.mark.parametrize("docs,status,text", [
    ([], 422, None),  # no documents at all
    ([("degree_certificate", "degree.pdf", PDF, "application/pdf")], 422, "registration certificate"),
    ([("registration_certificate", "reg.exe", b"MZ\x90\x00", "application/octet-stream")], 415, "pdf, jpg or png"),
    ([("registration_certificate", "reg.docx", b"PK\x03\x04", "application/msword")], 415, "pdf, jpg or png"),
    ([("registration_certificate", "reg.pdf", b"this is plain text", "application/pdf")], 415, "not a real pdf"),
    ([("registration_certificate", "reg.png", JPG, "image/png")], 415, "not a real png"),
    ([("registration_certificate", "reg.pdf", b"", "application/pdf")], 422, "empty"),
    ([("passport_selfie", "x.pdf", PDF, "application/pdf")], 422, "document type"),
])
def test_invalid_documents_rejected(client, docs, status, text):
    r = register_doctor(client, "dr.docs@example.com", docs=docs)
    assert r.status_code == status, r.text
    if text:
        assert text in str(r.json()["detail"]).lower()
    assert _count(User) == 0 and _doc_files() == []


def test_oversized_and_too_many_documents(client):
    big = PDF + b"0" * (get_settings().doctor_document_max_mb * 1024 * 1024)
    r = register_doctor(client, "dr.big@example.com", docs=[("registration_certificate", "big.pdf", big, "application/pdf")])
    assert r.status_code == 413 and "larger than" in r.json()["detail"]
    many = [("registration_certificate", f"r{i}.pdf", PDF, "application/pdf") for i in range(get_settings().doctor_document_max_files + 1)]
    assert register_doctor(client, "dr.many@example.com", docs=many).status_code == 422
    assert _count(User) == 0 and _doc_files() == []


def test_duplicate_registration_number_and_email(client):
    assert register_doctor(client, "dr.one@example.com").status_code == 201
    # same number written differently (spaces, case) with the same council is a duplicate
    r = register_doctor(client, "dr.two@example.com", registration_number=" mmc/2015/ 12345 ")
    assert r.status_code == 409 and "registration number" in r.json()["detail"]
    # the same number at a different council is a different registration
    assert register_doctor(client, "dr.three@example.com", medical_council="Delhi Medical Council").status_code == 201
    # duplicate email (patients and doctors share one account table)
    register(client, "taken@example.com")
    r = register_doctor(client, "TAKEN@example.com", registration_number="KMC-777")
    assert r.status_code == 409
    assert _count(DoctorApplication) == 2 and len(_doc_files()) == 4  # nothing left behind by the failed attempts


def test_registration_is_atomic_and_removes_files_on_failure(client, monkeypatch):
    from app.services import doctor_onboarding

    real_add = doctor_onboarding.add_event

    def boom(*a, **k):  # fails after the files were written to disk
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(doctor_onboarding, "add_event", boom)
    with pytest.raises(RuntimeError):
        register_doctor(client, "dr.half@example.com")
    monkeypatch.setattr(doctor_onboarding, "add_event", real_add)
    assert _count(User) == 0 and _count(DoctorApplication) == 0 and _count(DoctorDocument) == 0 and _count(Doctor) == 0
    assert _doc_files() == []


def test_registration_options_are_public(client):
    r = client.get("/api/doctor-application/options")
    assert r.status_code == 200
    body = r.json()
    assert any(s["code"] == "general_medicine" for s in body["specialties"])
    assert "National Medical Commission (NMC)" in body["medical_councils"]
    assert {d["code"] for d in body["document_types"]} >= {"registration_certificate", "degree_certificate"}


# ------------------------------------------------------------------ separate portals
def test_portal_separation(client):
    verified_doctor(client)
    register(client, "pat@example.com")
    login = lambda e, portal, pw="password123": client.post("/api/auth/login", json={"email": e, "password": pw, "portal": portal})  # noqa: E731
    r = login("dr.kavya@example.com", "patient")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "wrong_portal" and "doctor sign-in" in r.json()["detail"]["message"]
    r = login("pat@example.com", "doctor")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "wrong_portal"
    assert login("pat@example.com", "admin").status_code == 403
    # a wrong password never reveals the account type
    assert login("dr.kavya@example.com", "patient", "wrong-pass").status_code == 401
    assert login("dr.kavya@example.com", "doctor").status_code == 200
    assert login("pat@example.com", "patient").status_code == 200
    assert login("pat@example.com", None).status_code == 200  # no portal given: still works (backwards compatible)
    assert client.post("/api/auth/login", json={"email": "pat@example.com", "password": "password123", "portal": "root"}).status_code == 422


# ------------------------------------------------------------------ doctor self-service
def test_pending_doctor_sees_status_and_can_add_documents(client):
    h, app_id = verified_doctor(client)
    me = client.get("/api/doctor-application", headers=h).json()
    assert me["status"] == "pending" and me["can_edit"] and not me["can_resubmit"]
    assert len(me["documents"]) == 2 and "stored_filename" not in me["documents"][0]
    r = client.post("/api/doctor-application/documents", headers=h, data={"document_types": ["identity_proof"]},
                    files=[("documents", ("id.jpg", JPG, "image/jpeg"))])
    assert r.status_code == 201, r.text
    assert len(r.json()["documents"]) == 3 and r.json()["history"][-1]["action"] == "document_added"
    bad = client.post("/api/doctor-application/documents", headers=h, data={"document_types": ["other"]},
                      files=[("documents", ("x.gif", b"GIF89a", "image/gif"))])
    assert bad.status_code == 415
    # cannot resubmit unless more information was requested
    assert client.post("/api/doctor-application/resubmit", headers=h, json={"note": "hi"}).status_code == 409
    # patients cannot use the doctor application endpoints
    ph = register(client)
    assert client.get("/api/doctor-application", headers=ph).status_code == 403


# ------------------------------------------------------------------ admin review
def test_admin_lists_and_inspects_applications(client):
    _, app_id = verified_doctor(client)
    ah = _admin(client)
    rows = client.get("/api/admin/doctor-applications", headers=ah).json()
    assert [r["id"] for r in rows] == [app_id] and rows[0]["document_count"] == 2 and rows[0]["status"] == "pending"
    assert client.get("/api/admin/doctor-applications?status=approved", headers=ah).json() == []
    assert client.get("/api/admin/doctor-applications/summary", headers=ah).json()["pending"] == 1
    detail = client.get(f"/api/admin/doctor-applications/{app_id}", headers=ah).json()
    assert detail["email"] == "dr.kavya@example.com" and detail["allowed_actions"] == ["approve", "reject", "request_info"]
    assert detail["history"][0]["action"] == "submitted"
    doc = next(d for d in detail["documents"] if d["doc_type"] == "registration_certificate")
    r = client.get(f"/api/admin/doctor-applications/{app_id}/documents/{doc['id']}", headers=ah)
    assert r.status_code == 200 and r.content == PDF and r.headers["content-type"] == "application/pdf"
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"/api/admin/doctor-applications/{app_id + 99}/documents/{doc['id']}", headers=ah).status_code == 404
    with SessionLocal() as db:
        actions = set(db.scalars(select(AuditLog.action)))
    assert {"admin.view_doctor_application", "admin.view_doctor_document", "auth.register_doctor"} <= actions


def test_document_access_is_admin_only(client):
    dh, app_id = verified_doctor(client)
    ah = _admin(client)
    doc_id = client.get(f"/api/admin/doctor-applications/{app_id}", headers=ah).json()["documents"][0]["id"]
    url = f"/api/admin/doctor-applications/{app_id}/documents/{doc_id}"
    ph = register(client)
    assert client.get(url).status_code == 401
    assert client.get(url, headers=ph).status_code == 403
    assert client.get(url, headers=dh).status_code == 403  # not even the doctor who uploaded it
    for path in ("/api/admin/doctor-applications", f"/api/admin/doctor-applications/{app_id}"):
        assert client.get(path, headers=ph).status_code == 403
        assert client.get(path, headers=dh).status_code == 403
    assert client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=dh, json={}).status_code == 403
    assert client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ph, json={}).status_code == 403
    # the stored file is not reachable through any public URL
    stored = _doc_files()[0]
    for guess in (f"/{stored.name}", f"/storage/doctor_documents/application_{app_id}/{stored.name}",
                  f"/doctor_documents/application_{app_id}/{stored.name}", f"/assets/../../backend/storage/doctor_documents/application_{app_id}/{stored.name}"):
        r = client.get(guess)
        assert stored.read_bytes() not in r.content


def test_approve_flow_updates_directory_and_notifies(client):
    dh, app_id = verified_doctor(client)
    ah = _admin(client)
    r = client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={"reason": None})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved" and r.json()["email_sent"] is True and r.json()["decided_by"]["email"] == "admin@example.com"
    assert [h["action"] for h in r.json()["history"]] == ["submitted", "approved"]
    assert any("approved" in m.subject for m in _emails_to("dr.kavya@example.com"))
    assert client.get("/api/auth/me", headers=dh).json()["doctor_status"] == "approved"
    with SessionLocal() as db:
        d = db.scalar(select(Doctor).join(User, User.id == Doctor.user_id).where(User.email == "dr.kavya@example.com"))
        assert d.verification_status == "verified"
        assert "Not checked against an official medical council register" in d.verification_source
        log = db.scalar(select(AuditLog).where(AuditLog.action == "admin.doctor_application.approve"))
        assert log.details["from"] == "pending" and log.details["to"] == "approved"
    # now visible to patients in the directory
    ph = register(client)
    assert any(x["full_name"] == "Dr. Kavya Nair" for x in client.get("/api/doctors", headers=ph).json())
    # an approved application cannot be approved or rejected again
    assert client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={}).status_code == 409
    assert client.post(f"/api/admin/doctor-applications/{app_id}/reject", headers=ah, json={"reason": "changed my mind about it"}).status_code == 409


def test_reject_requires_reason_and_notifies(client):
    dh, app_id = verified_doctor(client)
    ah = _admin(client)
    for body in ({}, {"reason": ""}, {"reason": "too short"}):
        r = client.post(f"/api/admin/doctor-applications/{app_id}/reject", headers=ah, json=body)
        assert r.status_code == 422 and "reason" in r.json()["detail"]
    reason = "Registration number does not match the uploaded certificate."
    r = client.post(f"/api/admin/doctor-applications/{app_id}/reject", headers=ah, json={"reason": reason})
    assert r.status_code == 200 and r.json()["status"] == "rejected" and r.json()["status_reason"] == reason
    mail = [m for m in _emails_to("dr.kavya@example.com") if "Update on your" in m.subject][-1]
    assert reason in mail.body
    me = client.get("/api/doctor-application", headers=dh).json()
    assert me["status"] == "rejected" and me["status_reason"] == reason and not me["can_edit"]
    # rejected is final: no more uploads, no approval
    assert client.post("/api/doctor-application/documents", headers=dh, data={"document_types": ["other"]},
                       files=[("documents", ("x.pdf", PDF, "application/pdf"))]).status_code == 409
    assert client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={}).status_code == 409


def test_request_info_then_resubmit_then_approve(client):
    dh, app_id = verified_doctor(client)
    ah = _admin(client)
    assert client.post(f"/api/admin/doctor-applications/{app_id}/request-info", headers=ah, json={"reason": "short"}).status_code == 422
    req = "Please upload a clearer scan of your registration certificate."
    r = client.post(f"/api/admin/doctor-applications/{app_id}/request-info", headers=ah, json={"reason": req})
    assert r.status_code == 200 and r.json()["status"] == "needs_info"
    assert any(req in m.body for m in _emails_to("dr.kavya@example.com"))
    me = client.get("/api/doctor-application", headers=dh).json()
    assert me["status"] == "needs_info" and me["status_reason"] == req and me["can_resubmit"]
    # admin cannot approve while waiting for the doctor
    assert client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={}).status_code == 409
    r = client.post("/api/doctor-application/documents", headers=dh, data={"document_types": ["registration_certificate"]},
                    files=[("documents", ("clear-scan.pdf", PDF, "application/pdf"))])
    assert r.status_code == 201
    # resubmission may correct details; validation still applies
    assert client.post("/api/doctor-application/resubmit", headers=dh, json={"phone": "nope"}).status_code == 422
    r = client.post("/api/doctor-application/resubmit", headers=dh, json={"note": "Uploaded a clearer scan.", "years_experience": 10})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending" and r.json()["years_experience"] == 10
    assert [h["action"] for h in r.json()["history"]] == ["submitted", "info_requested", "document_added", "resubmitted"]
    assert any("updated AIRA application" in m.subject for m in _emails_to("dr.kavya@example.com"))
    r = client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={})
    assert r.status_code == 200 and r.json()["status"] == "approved"


def test_resubmit_cannot_take_another_doctors_registration(client):
    verified_doctor(client, "dr.a@example.com")
    dh, app_id = verified_doctor(client, "dr.b@example.com", registration_number="MMC-55555")
    ah = _admin(client)
    client.post(f"/api/admin/doctor-applications/{app_id}/request-info", headers=ah, json={"reason": "Please check your registration number."})
    r = client.post("/api/doctor-application/resubmit", headers=dh, json={"registration_number": "MMC/2015/12345"})
    assert r.status_code == 409


def test_suspend_and_reinstate(client):
    dh, app_id = verified_doctor(client)
    ah = _admin(client)
    assert client.post(f"/api/admin/doctor-applications/{app_id}/suspend", headers=ah, json={"reason": "Pending investigation of a complaint."}).status_code == 409
    client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={})
    assert client.post(f"/api/admin/doctor-applications/{app_id}/suspend", headers=ah, json={}).status_code == 422
    r = client.post(f"/api/admin/doctor-applications/{app_id}/suspend", headers=ah, json={"reason": "Pending investigation of a complaint."})
    assert r.status_code == 200 and r.json()["status"] == "suspended"
    with SessionLocal() as db:  # hidden from patients again
        assert db.scalar(select(Doctor.verification_status).where(Doctor.registration_number == "MMC/2015/12345")) == "unverified"
    r = client.post(f"/api/admin/doctor-applications/{app_id}/reinstate", headers=ah, json={})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert any("restored" in m.subject for m in _emails_to("dr.kavya@example.com"))


def test_decision_survives_email_failure(client, monkeypatch):
    from app.services import doctor_onboarding
    from app.services.email import EmailDeliveryError

    _, app_id = verified_doctor(client)
    ah = _admin(client)

    def broken(*a, **k):
        raise EmailDeliveryError("SMTP delivery failed: TimeoutError")

    monkeypatch.setattr(doctor_onboarding, "send_email", broken)
    r = client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={})
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["email_sent"] is False
    with SessionLocal() as db:
        log = db.scalar(select(AuditLog).where(AuditLog.action == "admin.doctor_application.approve"))
        assert log.details["email_sent"] is False


def test_admin_created_doctor_gets_pending_application_without_documents(client):
    ah = _admin(client)
    r = client.post("/api/admin/users", headers=ah, json={
        "email": "dr.staff@example.com", "password": "password123", "full_name": "Dr. Staff", "role": "doctor",
        "specialty_code": "cardiology", "registration_number": "dmc 4455"})
    assert r.status_code == 201 and r.json()["doctor_status"] == "pending"
    app_id = client.get("/api/admin/doctor-applications", headers=ah).json()[0]["id"]
    # cannot be approved until documents and council are provided
    r = client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={})
    assert r.status_code == 409 and "no documents" in r.json()["detail"]
    # switching an admin to the doctor role also requires review
    r = client.post("/api/admin/users", headers=ah, json={"email": "a2@example.com", "password": "password123", "full_name": "Second Admin", "role": "admin"})
    r = client.patch(f"/api/admin/users/{r.json()['id']}", headers=ah, json={"role": "doctor"})
    assert r.status_code == 200 and r.json()["doctor_status"] == "pending"


def test_secrets_are_hashed(client):
    verified_doctor(client)
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "dr.kavya@example.com"))
        assert u.password_hash.startswith("$2b$") and "password123" not in u.password_hash
        for otp in u.email_otps:
            assert len(otp.code_hash) == 64 and not otp.code_hash.isdigit()


def test_migration_0006_only_approves_listed_demo_doctor(tmp_path):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    from app.database import BACKEND_DIR

    url = f"sqlite:///{tmp_path}/mig.db"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "0005")
    eng = create_engine(url)
    with eng.begin() as c:
        for email, role in (("doctor@aira.demo", "doctor"), ("dr.legacy@hospital.org", "doctor"), ("impostor@aira.demo", "doctor"),
                            ("p@example.com", "patient"), ("admin@aira.demo", "admin")):
            c.execute(text("INSERT INTO users (email, password_hash, full_name, role, is_active, created_at) "
                           "VALUES (:e, 'x', 'n', :r, 1, '2026-01-01 00:00:00')"), {"e": email, "r": role})
        legacy = c.execute(text("SELECT id FROM users WHERE email='dr.legacy@hospital.org'")).scalar()
        sp = c.execute(text("SELECT id FROM specialties WHERE code='cardiology'")).scalar()
        c.execute(text("INSERT INTO doctors (full_name, specialty_id, registration_number, verification_status, user_id, is_active, "
                       "created_at, updated_at) VALUES ('Dr L', :sp, 'REG-1', 'verified', :u, 1, '2026-01-01', '2026-01-01')"),
                  {"sp": sp, "u": legacy})
    command.upgrade(cfg, "0006")
    with eng.connect() as c:
        rows = {e: (s, r) for e, s, r in c.execute(text(
            "SELECT u.email, a.status, a.registration_number FROM doctor_applications a JOIN users u ON u.id = a.user_id"))}
        events = c.execute(text("SELECT count(*) FROM doctor_application_events")).scalar()
    assert rows == {"doctor@aira.demo": ("approved", None), "dr.legacy@hospital.org": ("pending", "REG-1"),
                    "impostor@aira.demo": ("pending", None)}
    assert events == 3
    command.downgrade(cfg, "0005")
