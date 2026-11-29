"""Phase 4: only APPROVED doctors (and admins) reach clinical features. Enforced in the backend, endpoint by endpoint."""
from pathlib import Path

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import DoctorApplication, User
from tests.conftest import register
from tests.doctor_helpers import set_status, verified_doctor
from tests.test_doctors import _admin

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "sample_reports"


@pytest.fixture()
def world(client):
    """A consenting patient with a consultation and a report, plus a non-consenting patient."""
    shared = register(client, "shared@example.com", consent_share_with_doctors=True)
    private = register(client, "private@example.com")
    cid = client.post("/api/consultations", json={}, headers=shared).json()["id"]
    r = client.post(f"/api/consultations/{cid}/messages", json={"content": "I have a cough for 3 days"}, headers=shared)
    assert r.status_code == 200, r.text
    rid = client.post("/api/reports", headers=shared, data={"title": "CBC", "report_type": "lab"},
                      files={"file": ("cbc.pdf", (SAMPLES / "cbc.pdf").read_bytes(), "application/pdf")}).json()["id"]
    private_cid = client.post("/api/consultations", json={}, headers=private).json()["id"]
    with SessionLocal() as db:
        pid = db.scalar(select(User).where(User.email == "shared@example.com")).patient.id
        private_pid = db.scalar(select(User).where(User.email == "private@example.com")).patient.id
    return {"client": client, "shared": shared, "private": private, "cid": cid, "rid": rid, "pid": pid,
            "private_cid": private_cid, "private_pid": private_pid}


def clinical_requests(w):
    """(method, path, json) for every clinical endpoint a doctor could call."""
    return [
        ("get", "/api/doctor/patients", None),
        ("get", f"/api/doctor/patients/{w['pid']}", None),
        ("get", "/api/doctor/review-queue", None),
        ("post", f"/api/doctor/consultations/{w['cid']}/review", {"note": "Looks fine, rest and fluids."}),
        ("get", f"/api/consultations/{w['cid']}", None),
        ("get", f"/api/consultations/{w['cid']}/recommendation", None),
        ("get", f"/api/reports/{w['rid']}/file", None),
        ("get", "/api/analytics/system", None),
        ("get", "/api/analytics/me", None),
    ]


def _call(client, method, path, body, headers):
    return getattr(client, method)(path, headers=headers, **({"json": body} if body is not None else {}))


@pytest.mark.parametrize("status", ["pending", "needs_info", "rejected", "suspended", "not_submitted"])
def test_unapproved_doctor_is_blocked_everywhere(world, status):
    c = world["client"]
    h, app_id = verified_doctor(c)
    if status == "not_submitted":
        with SessionLocal() as db:
            db.delete(db.get(DoctorApplication, app_id))
            db.commit()
    else:
        set_status(app_id, status)
    for method, path, body in clinical_requests(world):
        r = _call(c, method, path, body, h)
        assert r.status_code == 403, (status, path, r.status_code, r.text)
        assert r.json()["detail"]["code"] == "doctor_not_approved" and r.json()["detail"]["doctor_status"] == status
    # existence of records is not revealed either: a missing id gives the same answer as a real one
    assert _call(c, "get", "/api/doctor/patients/99999", None, h).status_code == 403
    # the doctor can still sign in and read their own application status (except when none exists)
    assert c.get("/api/auth/me", headers=h).json()["doctor_status"] == status
    assert c.get("/api/doctor-application", headers=h).status_code == 200


def test_approved_doctor_has_clinical_access_within_consent(world):
    c = world["client"]
    h, app_id = verified_doctor(c)
    ah = _admin(c)
    assert c.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={}).status_code == 200
    for method, path, body in clinical_requests(world):
        r = _call(c, method, path, body, h)
        assert r.status_code == 200, (path, r.status_code, r.text)
    assert [p["email"] for p in c.get("/api/doctor/patients", headers=h).json()] == ["shared@example.com"]
    # consent still applies to approved doctors
    assert c.get(f"/api/doctor/patients/{world['private_pid']}", headers=h).status_code == 403
    assert c.get(f"/api/consultations/{world['private_cid']}", headers=h).status_code == 403


def test_suspension_takes_effect_immediately_for_an_existing_session(world):
    c = world["client"]
    h, app_id = verified_doctor(c)
    ah = _admin(c)
    c.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={})
    assert c.get("/api/doctor/patients", headers=h).status_code == 200
    c.post(f"/api/admin/doctor-applications/{app_id}/suspend", headers=ah, json={"reason": "Registration under review by council."})
    assert c.get("/api/doctor/patients", headers=h).status_code == 403  # same token, no new login needed
    c.post(f"/api/admin/doctor-applications/{app_id}/reinstate", headers=ah, json={})
    assert c.get("/api/doctor/patients", headers=h).status_code == 200


def test_disabled_doctor_account_is_locked_out(world):
    c = world["client"]
    h, app_id = verified_doctor(c)
    ah = _admin(c)
    c.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={})
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    assert c.patch(f"/api/admin/users/{uid}", headers=ah, json={"is_active": False}).status_code == 200
    assert c.get("/api/doctor/patients", headers=h).status_code == 401
    r = c.post("/api/auth/login", json={"email": "dr.kavya@example.com", "password": "password123", "portal": "doctor"})
    assert r.status_code == 403 and "disabled" in r.json()["detail"]


def test_doctors_cannot_use_patient_only_features(world):
    c = world["client"]
    h, app_id = verified_doctor(c)
    set_status(app_id, "approved")
    assert c.post("/api/consultations", json={}, headers=h).status_code == 403
    assert c.post(f"/api/consultations/{world['cid']}/messages", json={"content": "hello"}, headers=h).status_code == 403
    assert c.get("/api/patients/me", headers=h).status_code == 403


@pytest.mark.parametrize("who", ["patient", "pending_doctor", "approved_doctor"])
def test_non_admins_cannot_reach_admin_routes(world, who):
    c = world["client"]
    if who == "patient":
        h = world["shared"]
    else:
        h, app_id = verified_doctor(c)
        if who == "approved_doctor":
            set_status(app_id, "approved")
    for method, path, body in [
        ("get", "/api/admin/users", None), ("post", "/api/admin/users", {"email": "x@example.com", "password": "password123", "full_name": "X", "role": "admin"}),
        ("patch", "/api/admin/users/1", {"is_active": False}), ("get", "/api/admin/audit", None), ("post", "/api/admin/retention/purge", None),
        ("get", "/api/admin/doctors", None), ("get", "/api/admin/doctor-applications", None),
        ("get", "/api/admin/doctor-applications/summary", None), ("get", "/api/admin/doctor-applications/1", None),
        ("post", "/api/admin/doctor-applications/1/approve", {}), ("post", "/api/knowledge/reindex", None),
    ]:
        r = _call(c, method, path, body, h)
        assert r.status_code == 403, (who, path, r.status_code)


def test_patients_cannot_see_each_other(world):
    c = world["client"]
    p = world["private"]
    assert c.get(f"/api/consultations/{world['cid']}", headers=p).status_code == 404
    assert c.get(f"/api/reports/{world['rid']}/file", headers=p).status_code == 404
    assert c.get(f"/api/doctor/patients/{world['pid']}", headers=p).status_code == 403
    assert c.get("/api/doctor/review-queue", headers=p).status_code == 403


def test_tampered_or_missing_tokens_rejected(world):
    import jwt

    c = world["client"]
    h, app_id = verified_doctor(c)
    assert c.get("/api/doctor/patients").status_code == 401
    assert c.get("/api/doctor/patients", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    # a token signed with another key, claiming to be the admin, is rejected
    forged = jwt.encode({"sub": "1", "role": "admin"}, "attacker-key-that-is-long-enough-for-hs256", algorithm="HS256")
    assert c.get("/api/admin/users", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    # the role inside a genuine token is not trusted: permissions come from the database on every request
    from app.auth.security import create_access_token

    uid = c.get("/api/auth/me", headers=h).json()["id"]
    claims_admin = create_access_token(uid, "admin")
    assert c.get("/api/admin/users", headers={"Authorization": f"Bearer {claims_admin}"}).status_code == 403
    assert c.get("/api/doctor/patients", headers={"Authorization": f"Bearer {claims_admin}"}).status_code == 403


def test_directory_verify_cannot_bypass_application_review(client):
    _, app_id = verified_doctor(client)
    ah = _admin(client)
    entry = next(d for d in client.get("/api/admin/doctors", headers=ah).json() if d["full_name"] == "Dr. Kavya Nair")
    r = client.post(f"/api/admin/doctors/{entry['id']}/verify", headers=ah, json={"verification_source": "Looked at it, seemed fine"})
    assert r.status_code == 409 and "Doctor applications" in r.json()["detail"]
    client.post(f"/api/admin/doctor-applications/{app_id}/approve", headers=ah, json={})
    r = client.post(f"/api/admin/doctors/{entry['id']}/verify", headers=ah, json={"verification_source": "NMC register, checked 2026-11-23"})
    assert r.status_code == 200
