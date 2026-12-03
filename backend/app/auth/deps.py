"""FastAPI dependencies for authentication, role checks and patient-level data isolation."""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.database import get_db
from app.models import Patient, Role, User

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = decode_access_token(creds.credentials)
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or disabled")
    if not user.email_verified:
        # Tokens are only issued after verification, but a token issued before this rule existed must not
        # keep working for an account whose email has never been confirmed.
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "email_not_verified", "message": "Please verify your email address to continue.",
                                                        "email": user.email})
    return user


def require_roles(*roles: Role):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user

    return checker


DOCTOR_NOT_APPROVED_MESSAGES = {
    "pending": "Your doctor application is still under review. Clinical features unlock once an AIRA administrator approves it.",
    "needs_info": "An administrator has asked for more information about your application. Clinical features are locked until it is approved.",
    "rejected": "Your doctor application was not approved, so clinical features are not available.",
    "suspended": "Your access to clinical features has been suspended by an administrator.",
    "not_submitted": "This doctor account has no approved credential application. Please contact the AIRA administrator.",
}


def ensure_clinical_access(user: User) -> None:
    """Clinical features (patient records, consultations, review queue, reports) are for administrators and for
    doctors whose credentials an administrator has APPROVED. Email verification alone is not enough."""
    if user.role == Role.admin or user.is_approved_doctor:
        return
    if user.role == Role.doctor:
        status_ = user.doctor_status
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "doctor_not_approved", "doctor_status": status_,
                                                        "message": DOCTOR_NOT_APPROVED_MESSAGES.get(status_, DOCTOR_NOT_APPROVED_MESSAGES["not_submitted"])})
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")


def require_clinician(user: User = Depends(get_current_user)) -> User:
    """Admin, or a doctor with an approved credential application."""
    ensure_clinical_access(user)
    return user


def get_current_patient(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Patient:
    """The patient profile belonging to the logged-in patient user."""
    if user.role != Role.patient or user.patient is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This action is only available to patient accounts")
    return user.patient


def resolve_patient_access(patient_id: int, user: User, db: Session) -> Patient:
    """Authorization rule for reading a patient's record.

    - patients: only their own record
    - doctors: only if their credentials are APPROVED, and only patients who consented to share with doctors
    - admins: any record (system management)
    """
    if user.role != Role.patient:
        ensure_clinical_access(user)  # checked first, so unapproved doctors learn nothing about which records exist
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    if user.role == Role.patient and patient.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    if user.role == Role.doctor and not patient.consent_share_with_doctors and not shared_by_appointment(db, patient.id, user.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Patient has not consented to share records with doctors")
    return patient


def shared_by_appointment(db: Session, patient_id: int, doctor_id: int) -> bool:
    """A patient can also share their AIRA records with ONE doctor, by ticking 'share' when booking an appointment with them.
    The permission lasts while that appointment is booked or completed; it ends if the appointment is cancelled."""
    from sqlalchemy import select

    from app.models import Appointment

    return db.scalar(select(Appointment.id).where(Appointment.patient_id == patient_id, Appointment.doctor_id == doctor_id,
                                                  Appointment.share_records.is_(True), Appointment.status != "cancelled").limit(1)) is not None
