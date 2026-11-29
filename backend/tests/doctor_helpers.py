"""Shared helpers for doctor onboarding / access tests."""
from app.database import SessionLocal
from app.models import DoctorApplication, User
from sqlalchemy import select

from tests.conftest import latest_code

PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64

FIELDS = {
    "full_name": "Dr. Kavya Nair", "password": "password123", "phone": "+91 98765 43210",
    "registration_number": "MMC/2015/12345", "medical_council": "Maharashtra Medical Council",
    "qualifications": "MBBS, MD (General Medicine)", "specialty_code": "general_medicine", "years_experience": "9",
    "hospital": "City Hospital", "city": "Pune", "declaration": "true",
}


def doctor_form(email="dr.kavya@example.com", docs=None, **overrides):
    data = {**FIELDS, "email": email, **overrides}
    data = {k: v for k, v in data.items() if v is not None}
    docs = docs if docs is not None else [("registration_certificate", "registration.pdf", PDF, "application/pdf"),
                                          ("degree_certificate", "degree.png", PNG, "image/png")]
    data["document_types"] = [d[0] for d in docs]
    files = [("documents", (name, content, ctype)) for _, name, content, ctype in docs]
    return data, files


def register_doctor(client, email="dr.kavya@example.com", docs=None, **overrides):
    data, files = doctor_form(email, docs, **overrides)
    return client.post("/api/auth/register/doctor", data=data, files=files or None)


def verified_doctor(client, email="dr.kavya@example.com", **overrides):
    """Register a doctor, confirm the email code and return (headers, application_id)."""
    r = register_doctor(client, email, **overrides)
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/verify-email", json={"email": email, "code": latest_code(email)})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        app_id = db.scalar(select(DoctorApplication.id).join(User, User.id == DoctorApplication.user_id).where(User.email == email))
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, app_id


def set_status(app_id, status):
    with SessionLocal() as db:
        db.get(DoctorApplication, app_id).status = status
        db.commit()
