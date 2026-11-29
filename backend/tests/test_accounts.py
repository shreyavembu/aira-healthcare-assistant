"""Account creation writes the right rows, atomically, with hashed passwords."""
import pytest
from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import ConsentRecord, Doctor, Patient, User
from tests.conftest import register
from tests.test_doctors import _admin


def _count(model, *where):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def test_patient_registration_creates_user_profile_and_consents(client):
    register(client, "new@example.com", consent_share_with_doctors=True)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "new@example.com"))
        assert user.role.value == "patient"
        assert user.password_hash != "password123" and user.password_hash.startswith("$2b$")  # bcrypt hash, never plain text
        assert user.patient is not None and user.patient.consent_data_processing is True
        consents = {(c.consent_type, c.granted, c.recorded_via) for c in user.patient.consents}
        assert consents == {("data_processing", True, "registration"), ("share_with_doctors", True, "registration")}


def test_registration_is_atomic_when_a_step_fails(client, monkeypatch):
    import app.services.accounts as accounts

    def fail_after_inserts(db):  # the INSERTs have been flushed, then the final commit "fails"
        raise RuntimeError("simulated database failure")

    monkeypatch.setattr(accounts, "_commit_or_rollback", fail_after_inserts)
    body = {"email": "half@example.com", "password": "password123", "full_name": "Half Made", "consent_data_processing": True}
    with pytest.raises(RuntimeError):
        client.post("/api/auth/register", json=body)
    assert _count(User, User.email == "half@example.com") == 0
    assert _count(Patient) == 0 and _count(ConsentRecord) == 0  # nothing left behind


def test_duplicate_email_rejected(client):
    register(client, "dup@example.com")
    r = client.post("/api/auth/register", json={"email": "DUP@example.com", "password": "password123", "full_name": "X", "consent_data_processing": True})
    assert r.status_code == 409


def test_admin_creates_doctor_with_linked_unverified_profile(client):
    ah = _admin(client)
    r = client.post("/api/admin/users", headers=ah, json={
        "email": "dr.new@example.com", "password": "password123", "full_name": "Dr. New Account", "role": "doctor",
        "specialty_code": "dermatology", "registration_number": "TEST-123", "city": "Pune"})
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "dr.new@example.com"))
        doc = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
        assert user.role.value == "doctor" and user.patient is None
        assert doc.specialty.code == "dermatology" and doc.verification_status == "unverified"
    # unverified directory entries are not shown to patients
    ph = register(client)
    assert all(d["full_name"] != "Dr. New Account" for d in client.get("/api/doctors", headers=ph).json())


def test_admin_doctor_creation_rolls_back_on_invalid_specialty(client):
    ah = _admin(client)
    r = client.post("/api/admin/users", headers=ah, json={
        "email": "dr.bad@example.com", "password": "password123", "full_name": "Dr. Bad", "role": "doctor", "specialty_code": "astrology"})
    assert r.status_code == 400
    assert _count(User, User.email == "dr.bad@example.com") == 0  # the users row inserted before the failure was rolled back


def test_admin_cannot_create_patient_accounts(client):
    ah = _admin(client)
    r = client.post("/api/admin/users", headers=ah, json={"email": "p@example.com", "password": "password123", "full_name": "P", "role": "patient"})
    assert r.status_code == 422  # patients register themselves so that consent comes from them


def test_consent_change_is_recorded(client):
    h = register(client, "consent@example.com")
    client.patch("/api/patients/me", json={"consent_share_with_doctors": True}, headers=h)
    with SessionLocal() as db:
        p = db.scalar(select(User).where(User.email == "consent@example.com")).patient
        assert [(c.consent_type, c.granted, c.recorded_via) for c in p.consents][-1] == ("share_with_doctors", True, "profile")
