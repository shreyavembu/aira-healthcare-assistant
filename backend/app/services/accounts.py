"""Account creation — every account type is created in ONE database transaction.

A transaction means "all or nothing": the rows below are written together and committed once.
If any step fails (duplicate email, invalid data, database error), `db.rollback()` undoes every
row written so far, so the database never contains half-created accounts (e.g. a user with no profile).

  Patient self-registration  -> users (role=patient) + patients + consent_records (x2)
  Doctor self-registration   -> see services/doctor_onboarding.py (users + doctor_applications + documents + doctors)
  Admin creates a doctor     -> users (role=doctor)  + doctors (directory profile, status 'unverified', linked by user_id)
                                + doctor_applications (status 'pending': an admin-created doctor still needs credential review)
  Admin creates an admin     -> users (role=admin)

Passwords are never stored: only a salted bcrypt hash (auth/security.py).
"""
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.models import ConsentRecord, Doctor, Patient, Role, Specialty, User
from app.models._common import utcnow


class AccountError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _ensure_email_free(db: Session, email: str) -> str:
    email = email.strip().lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise AccountError("An account with this email already exists", 409)
    return email


def _commit_or_rollback(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as e:  # e.g. two registrations with the same email at the same moment
        db.rollback()
        raise AccountError("An account with this email already exists", 409) from e
    except Exception:
        db.rollback()
        raise


def create_patient_account(db: Session, *, email: str, password: str, full_name: str, consent_data_processing: bool,
                           consent_share_with_doctors: bool = False, date_of_birth: date | None = None,
                           gender: str | None = None, preferred_language: str = "en") -> User:
    if not consent_data_processing:
        raise AccountError("Consent to data processing is required to use AIRA")
    try:
        user = User(email=_ensure_email_free(db, email), password_hash=hash_password(password), full_name=full_name.strip(), role=Role.patient)
        now = utcnow()
        user.patient = Patient(
            date_of_birth=date_of_birth, gender=gender, preferred_language=preferred_language or "en",
            consent_data_processing=True, consent_share_with_doctors=consent_share_with_doctors, consent_updated_at=now,
        )
        user.patient.consents = [
            ConsentRecord(consent_type="data_processing", granted=True, recorded_via="registration", recorded_at=now),
            ConsentRecord(consent_type="share_with_doctors", granted=consent_share_with_doctors, recorded_via="registration", recorded_at=now),
        ]
        db.add(user)
        db.flush()  # sends the INSERTs (users -> patients -> consent_records) inside the open transaction
        _commit_or_rollback(db)
        return user
    except Exception:
        db.rollback()
        raise


def create_staff_account(db: Session, *, email: str, password: str, full_name: str, role: str,
                         specialty_code: str | None = None, qualifications: str | None = None,
                         registration_number: str | None = None, hospital: str | None = None, city: str | None = None,
                         created_by: User | None = None) -> User:
    """Admin-created accounts. Patients must self-register (their consent must come from them)."""
    if role not in (Role.doctor.value, Role.admin.value):
        raise AccountError("Admins can create doctor or admin accounts. Patients register themselves so that they give their own consent.")
    try:
        user = User(email=_ensure_email_free(db, email), password_hash=hash_password(password), full_name=full_name.strip(), role=Role(role))
        db.add(user)
        db.flush()  # assigns user.id so the directory profile can reference it
        if user.role == Role.doctor:
            code = specialty_code or "general_medicine"
            specialty = db.scalar(select(Specialty).where(Specialty.code == code))
            if specialty is None:
                raise AccountError(f"Unknown specialty '{code}'")
            db.add(Doctor(full_name=user.full_name, specialty_id=specialty.id, qualifications=qualifications,
                          registration_number=registration_number, hospital=hospital, city=city,
                          verification_status="unverified", user_id=user.id, email=user.email))
            from app.services.doctor_onboarding import create_pending_application  # local import: avoids an import cycle

            create_pending_application(db, user, source="admin_created", actor=created_by, registration_number=registration_number,
                                       qualifications=qualifications, specialty_id=specialty.id, hospital=hospital, city=city)
            db.flush()
        _commit_or_rollback(db)
        return user
    except Exception:
        db.rollback()
        raise


def record_consent_change(db: Session, patient: Patient, consent_type: str, granted: bool) -> None:
    patient.consents.append(ConsentRecord(consent_type=consent_type, granted=granted, recorded_via="profile", recorded_at=utcnow()))
