"""Doctor onboarding: registration, credential documents, admin decisions and notifications.

Two separate checks protect AIRA's clinical features:
  1. email verification  (users.email_verified_at, services/otp.py)         - the person owns the email address
  2. credential approval  (doctor_applications.status == 'approved', here)  - an AIRA admin reviewed the
     registration details and documents.

AIRA is not connected to an official medical council register. "Approved" therefore means "reviewed by an
AIRA administrator", never "confirmed by the medical council"; every message and record says so.
"""
import hashlib
import logging
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.config import get_settings
from app.models import Doctor, DoctorApplication, DoctorApplicationEvent, DoctorDocument, Role, Specialty, User
from app.models._common import utcnow
from app.models.doctor_application import DOCUMENT_TYPES
from app.services.accounts import AccountError, _ensure_email_free
from app.services.email import EmailDeliveryError, send_email

log = logging.getLogger("aira.doctors")

# Councils offered in the registration form (free text is also accepted through "Other").
MEDICAL_COUNCILS = (
    "National Medical Commission (NMC)", "Andhra Pradesh Medical Council", "Bihar Medical Council", "Delhi Medical Council",
    "Gujarat Medical Council", "Karnataka Medical Council", "Kerala State Medical Councils", "Madhya Pradesh Medical Council",
    "Maharashtra Medical Council", "Punjab Medical Council", "Rajasthan Medical Council", "Tamil Nadu Medical Council",
    "Telangana State Medical Council", "Uttar Pradesh Medical Council", "West Bengal Medical Council",
)
DOCUMENT_LABELS = {
    "registration_certificate": "Medical registration certificate",
    "degree_certificate": "Degree certificate (MBBS / MD / MS …)",
    "identity_proof": "Government photo ID",
    "other": "Other supporting document",
}
# Accepted credential files: extension -> (content type, magic bytes at the start of the file)
ALLOWED_DOCUMENTS = {
    ".pdf": ("application/pdf", (b"%PDF-",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
}
APPLICATION_STATUSES_ORDER = {"pending": 0, "needs_info": 1, "approved": 2, "suspended": 3, "rejected": 4}  # review-queue order
STATUS_LABELS = {
    "pending": "Under review", "approved": "Approved", "rejected": "Not approved",
    "needs_info": "More information needed", "suspended": "Suspended", "not_submitted": "No application",
}
REGNO_RE = re.compile(r"^[A-Z0-9][A-Z0-9/\-.]{2,49}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{6,18}[0-9]$")


class OnboardingError(AccountError):
    """Validation or state error with an HTTP status code (subclass of AccountError so callers can treat both alike)."""


@dataclass
class IncomingDocument:
    doc_type: str
    filename: str
    data: bytes


# ---------------------------------------------------------------- validation
def normalise_registration_number(value: str) -> str:
    regno = re.sub(r"\s+", "", value or "").upper()
    if not REGNO_RE.match(regno):
        raise OnboardingError("Enter a valid medical registration number (3-50 letters, digits, '/', '-' or '.').", 422)
    return regno


def validate_phone(value: str) -> str:
    phone = (value or "").strip()
    if not PHONE_RE.match(phone) or not 7 <= len(re.sub(r"\D", "", phone)) <= 15:
        raise OnboardingError("Enter a valid phone number (7-15 digits, optional leading +).", 422)
    return phone


def validate_document(doc: IncomingDocument) -> tuple[str, str]:
    """Check one credential file. Returns (suffix, content_type). Raises OnboardingError."""
    s = get_settings()
    name = doc.filename or "document"
    if doc.doc_type not in DOCUMENT_TYPES:
        raise OnboardingError(f"Unknown document type '{doc.doc_type}'.", 422)
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_DOCUMENTS:
        raise OnboardingError(f"'{name}': only PDF, JPG or PNG files are accepted.", 415)
    if not doc.data:
        raise OnboardingError(f"'{name}' is empty.", 422)
    if len(doc.data) > s.doctor_document_max_mb * 1024 * 1024:
        raise OnboardingError(f"'{name}' is larger than {s.doctor_document_max_mb} MB.", 413)
    content_type, magics = ALLOWED_DOCUMENTS[suffix]
    if not any(doc.data.startswith(m) for m in magics):
        raise OnboardingError(f"'{name}' is not a real {suffix[1:].upper()} file (its contents do not match its name).", 415)
    return suffix, content_type


def _specialty(db: Session, code: str) -> Specialty:
    sp = db.scalar(select(Specialty).where(Specialty.code == code))
    if sp is None:
        raise OnboardingError(f"Unknown specialisation '{code}'.", 422)
    return sp


def _ensure_registration_free(db: Session, council: str, regno: str, exclude_application_id: int | None = None) -> None:
    q = select(DoctorApplication.id).where(func.lower(DoctorApplication.medical_council) == council.lower(),
                                           DoctorApplication.registration_number == regno)
    if exclude_application_id:
        q = q.where(DoctorApplication.id != exclude_application_id)
    if db.scalar(q):
        raise OnboardingError("An application with this registration number and medical council already exists. "
                              "If this is your registration, please contact the AIRA administrator.", 409)


# ---------------------------------------------------------------- storage
def document_dir(application_id: int) -> Path:
    return Path(get_settings().doctor_document_dir) / f"application_{application_id}"


def document_path(doc: DoctorDocument) -> Path:
    return document_dir(doc.application_id) / doc.stored_filename


def _store_documents(db: Session, application: DoctorApplication, docs: list[IncomingDocument], written: list[Path]) -> list[DoctorDocument]:
    """Write files to private storage and add rows (inside the caller's transaction). Paths written go into `written`."""
    folder = document_dir(application.id)
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    rows = []
    for doc in docs:
        suffix, content_type = validate_document(doc)
        stored = f"{uuid.uuid4().hex}{suffix}"
        path = folder / stored
        path.write_bytes(doc.data)
        os.chmod(path, 0o600)
        written.append(path)
        row = DoctorDocument(doc_type=doc.doc_type, original_filename=Path(doc.filename).name[:255] or stored,
                             stored_filename=stored, content_type=content_type, size_bytes=len(doc.data),
                             sha256=hashlib.sha256(doc.data).hexdigest(), uploaded_at=utcnow())
        application.documents.append(row)
        rows.append(row)
    db.flush()
    return rows


def _remove(paths: list[Path]) -> None:
    for p in paths:
        p.unlink(missing_ok=True)


def add_event(application: DoctorApplication, actor: User | None, action: str, from_status: str | None,
              to_status: str | None, note: str | None = None) -> None:
    application.events.append(DoctorApplicationEvent(actor_id=actor.id if actor else None, action=action, from_status=from_status,
                                                     to_status=to_status, note=note, created_at=utcnow()))


def _check_document_limits(application: DoctorApplication, new: list[IncomingDocument]) -> None:
    limit = get_settings().doctor_document_max_files
    if len(application.documents) + len(new) > limit:
        raise OnboardingError(f"At most {limit} documents can be attached to an application.", 422)


# ---------------------------------------------------------------- registration
def create_doctor_account(db: Session, *, email: str, password: str, full_name: str, phone: str, registration_number: str,
                          medical_council: str, qualifications: str, specialty_code: str, years_experience: int,
                          documents: list[IncomingDocument], hospital: str | None = None, city: str | None = None) -> User:
    """Self-registration of a doctor, in ONE transaction:
    users (role=doctor) + doctor_applications (pending) + doctor_documents + doctors (directory entry, unverified)
    + the first history event. Files written to disk are deleted again if anything fails."""
    full_name = (full_name or "").strip()
    medical_council = re.sub(r"\s+", " ", (medical_council or "").strip())
    qualifications = (qualifications or "").strip()
    if len(full_name) < 3:
        raise OnboardingError("Enter your full name.", 422)
    if len(medical_council) < 3:
        raise OnboardingError("Select or enter the medical council you are registered with.", 422)
    if len(qualifications) < 2:
        raise OnboardingError("Enter your qualifications (for example MBBS, MD).", 422)
    if years_experience is None or not 0 <= years_experience <= 70:
        raise OnboardingError("Years of experience must be between 0 and 70.", 422)
    phone = validate_phone(phone)
    regno = normalise_registration_number(registration_number)
    if not documents:
        raise OnboardingError("Upload at least your medical registration certificate.", 422)
    for d in documents:
        if d.doc_type not in DOCUMENT_TYPES:
            raise OnboardingError(f"Unknown document type '{d.doc_type}'.", 422)
    if not any(d.doc_type == "registration_certificate" for d in documents):
        raise OnboardingError("One of the documents must be your medical registration certificate.", 422)
    if len(documents) > get_settings().doctor_document_max_files:
        raise OnboardingError(f"At most {get_settings().doctor_document_max_files} documents can be uploaded.", 422)
    for d in documents:  # validate every file before writing anything
        validate_document(d)

    written: list[Path] = []
    try:
        specialty = _specialty(db, specialty_code)
        _ensure_registration_free(db, medical_council, regno)
        user = User(email=_ensure_email_free(db, email), password_hash=hash_password(password), full_name=full_name, role=Role.doctor)
        db.add(user)
        db.flush()
        app = DoctorApplication(user_id=user.id, status="pending", phone=phone, registration_number=regno,
                                medical_council=medical_council, qualifications=qualifications, specialty_id=specialty.id,
                                years_experience=years_experience, hospital=(hospital or "").strip() or None,
                                city=(city or "").strip() or None, source="self_registration", submitted_at=utcnow())
        db.add(app)
        db.flush()
        _store_documents(db, app, documents, written)
        add_event(app, user, "submitted", None, "pending", f"{len(documents)} document(s) uploaded at registration")
        # Directory entry: hidden from patients until the application is approved.
        db.add(Doctor(full_name=full_name, specialty_id=specialty.id, qualifications=qualifications, registration_number=regno,
                      hospital=app.hospital, city=app.city, phone=phone, email=user.email, verification_status="unverified",
                      user_id=user.id))
        db.commit()
        return user
    except IntegrityError as e:
        db.rollback()
        _remove(written)
        raise OnboardingError("An account or application with these details already exists.", 409) from e
    except Exception:
        db.rollback()
        _remove(written)
        raise


def create_pending_application(db: Session, user: User, *, source: str, actor: User | None, registration_number: str | None = None,
                               qualifications: str | None = None, specialty_id: int | None = None, hospital: str | None = None,
                               city: str | None = None, note: str | None = None) -> DoctorApplication:
    """For doctor accounts created by an admin (or switched to the doctor role): they also need credential review.
    Does not commit; the caller's transaction does."""
    regno = None
    if registration_number:
        try:
            regno = normalise_registration_number(registration_number)
        except OnboardingError:
            regno = registration_number.strip()[:50]
    app = DoctorApplication(user=user, status="pending", registration_number=regno, qualifications=qualifications,
                            specialty_id=specialty_id, hospital=hospital, city=city, source=source, submitted_at=utcnow())
    db.add(app)
    add_event(app, actor, "submitted", None, "pending", note or "Account created by an administrator; documents still to be provided.")
    return app


# ---------------------------------------------------------------- doctor self-service
EDITABLE_BY_DOCTOR = ("pending", "needs_info")


def add_documents(db: Session, application: DoctorApplication, docs: list[IncomingDocument], actor: User) -> list[DoctorDocument]:
    if application.status not in EDITABLE_BY_DOCTOR:
        raise OnboardingError("Documents can only be added while the application is under review or more information is requested.", 409)
    if not docs:
        raise OnboardingError("Choose at least one file.", 422)
    _check_document_limits(application, docs)
    for d in docs:
        validate_document(d)
    written: list[Path] = []
    try:
        rows = _store_documents(db, application, docs, written)
        add_event(application, actor, "document_added", application.status, application.status,
                  ", ".join(f"{DOCUMENT_LABELS[r.doc_type]}: {r.original_filename}" for r in rows))
        db.commit()
        return rows
    except Exception:
        db.rollback()
        _remove(written)
        raise


def resubmit(db: Session, application: DoctorApplication, actor: User, *, note: str | None, phone: str | None = None,
             registration_number: str | None = None, medical_council: str | None = None, qualifications: str | None = None,
             specialty_code: str | None = None, years_experience: int | None = None, hospital: str | None = None,
             city: str | None = None) -> DoctorApplication:
    """Doctor answers an information request: optionally corrects details, then the application returns to 'pending'."""
    if application.status != "needs_info":
        raise OnboardingError("You can only resubmit after the administrator has asked for more information.", 409)
    if phone is not None:
        application.phone = validate_phone(phone)
    if qualifications is not None:
        if len(qualifications.strip()) < 2:
            raise OnboardingError("Enter your qualifications (for example MBBS, MD).", 422)
        application.qualifications = qualifications.strip()
    if specialty_code is not None:
        application.specialty_id = _specialty(db, specialty_code).id
    if years_experience is not None:
        if not 0 <= years_experience <= 70:
            raise OnboardingError("Years of experience must be between 0 and 70.", 422)
        application.years_experience = years_experience
    if hospital is not None:
        application.hospital = hospital.strip() or None
    if city is not None:
        application.city = city.strip() or None
    if medical_council is not None or registration_number is not None:
        council = re.sub(r"\s+", " ", (medical_council if medical_council is not None else application.medical_council or "").strip())
        if len(council) < 3:
            raise OnboardingError("Select or enter the medical council you are registered with.", 422)
        regno = normalise_registration_number(registration_number if registration_number is not None else application.registration_number or "")
        _ensure_registration_free(db, council, regno, exclude_application_id=application.id)
        application.medical_council, application.registration_number = council, regno
    if not application.documents:
        raise OnboardingError("Upload at least your medical registration certificate before resubmitting.", 422)
    application.status = "pending"
    application.updated_at = utcnow()
    add_event(application, actor, "resubmitted", "needs_info", "pending", (note or "").strip()[:2000] or None)
    _sync_directory(db, application)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise OnboardingError("An application with this registration number and medical council already exists.", 409) from e
    return application


# ---------------------------------------------------------------- admin decisions
# action -> (allowed current statuses, new status, reason required?)
TRANSITIONS = {
    "approve": (("pending",), "approved", False),
    "reject": (("pending", "needs_info"), "rejected", True),
    "request_info": (("pending",), "needs_info", True),
    "suspend": (("approved",), "suspended", True),
    "reinstate": (("suspended",), "approved", False),
}
EVENT_NAMES = {"approve": "approved", "reject": "rejected", "request_info": "info_requested", "suspend": "suspended", "reinstate": "reinstated"}
APPROVAL_SOURCE = ("Credentials reviewed by an AIRA administrator (application #{id}, {date}). "
                   "Not checked against an official medical council register by AIRA.")


def decide(db: Session, application: DoctorApplication, admin: User, action: str, reason: str | None) -> DoctorApplication:
    if action not in TRANSITIONS:
        raise OnboardingError(f"Unknown action '{action}'.", 400)
    allowed, new_status, needs_reason = TRANSITIONS[action]
    if application.user_id == admin.id:
        raise OnboardingError("You cannot review your own application.", 403)
    if application.status not in allowed:
        raise OnboardingError(f"This application is '{application.status}'; it cannot be {EVENT_NAMES[action].replace('_', ' ')} now.", 409)
    reason = (reason or "").strip()
    if needs_reason and len(reason) < 10:
        raise OnboardingError("Please give a reason of at least 10 characters; the doctor will see it.", 422)
    if action == "approve":
        if not application.documents:
            raise OnboardingError("This application has no documents. Request more information instead of approving.", 409)
        if not application.registration_number or not application.medical_council:
            raise OnboardingError("Registration number and medical council are required before approval. Request more information.", 409)
    old = application.status
    now = utcnow()
    application.status = new_status
    application.status_reason = reason or None
    application.decided_at = now
    application.decided_by_id = admin.id
    application.updated_at = now
    add_event(application, admin, EVENT_NAMES[action], old, new_status, reason or None)
    _sync_directory(db, application, admin)
    db.commit()
    return application


def _sync_directory(db: Session, application: DoctorApplication, admin: User | None = None) -> None:
    """Keep the patient-facing directory in step: only approved doctors appear as 'verified'."""
    user = application.user
    d = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
    if d is None and application.status == "approved" and application.specialty_id:
        d = Doctor(full_name=user.full_name, specialty_id=application.specialty_id, user_id=user.id, email=user.email,
                   verification_status="unverified")
        db.add(d)
    if d is None:
        return
    if application.specialty_id:
        d.specialty_id = application.specialty_id
    d.registration_number = application.registration_number or d.registration_number
    d.qualifications = application.qualifications or d.qualifications
    d.hospital, d.city, d.phone = application.hospital or d.hospital, application.city or d.city, application.phone or d.phone
    if application.status == "approved":
        d.verification_status = "verified"
        d.verification_source = APPROVAL_SOURCE.format(id=application.id, date=utcnow().date().isoformat())
        d.verified_at = utcnow()
        d.verified_by_id = admin.id if admin else d.verified_by_id
        d.is_active = True
    elif d.verification_status == "verified":
        d.verification_status, d.verified_at, d.verified_by_id = "unverified", None, None


# ---------------------------------------------------------------- notifications
_EMAILS = {
    "received": ("Your AIRA doctor application has been received",
                 "Thank you for applying to use AIRA as a doctor. An AIRA administrator will review your registration details and "
                 "documents. You can sign in at any time to see the status of your application.\n\n"
                 "Until the application is approved you will not have access to patient records or clinical features."),
    "resubmitted": ("We received your updated AIRA application",
                    "Thank you for providing the additional information. Your application is back with an AIRA administrator for review."),
    "approved": ("Your AIRA doctor application has been approved",
                 "Good news: an AIRA administrator has reviewed your credentials and approved your application. You can now sign in "
                 "through the doctor portal and use AIRA's clinical features, including reviewing consultations that patients have "
                 "chosen to share with doctors."),
    "rejected": ("Update on your AIRA doctor application",
                 "An AIRA administrator has reviewed your application and was not able to approve it.\n\nReason given: {reason}\n\n"
                 "If you believe this is a mistake, please contact the AIRA administrator."),
    "needs_info": ("More information needed for your AIRA doctor application",
                   "An AIRA administrator needs more information before your application can be approved.\n\nRequest: {reason}\n\n"
                   "Please sign in through the doctor portal, open 'My application', upload any requested documents and resubmit."),
    "suspended": ("Your AIRA doctor access has been suspended",
                  "Your access to AIRA's clinical features has been suspended by an administrator.\n\nReason given: {reason}\n\n"
                  "Please contact the AIRA administrator if you have questions."),
    "reinstated": ("Your AIRA doctor access has been restored",
                   "An AIRA administrator has restored your access to AIRA's clinical features."),
}


def notify(user: User, kind: str, reason: str | None = None) -> bool:
    """Email the doctor about their application. Best effort: a mail failure never undoes the decision."""
    subject, body = _EMAILS[kind]
    text = (f"Hello {user.full_name},\n\n" + body.format(reason=reason or "(none given)") +
            "\n\nAIRA, AI Interactive Medical Assistant (academic prototype, not a medical device)")
    try:
        send_email(user.email, subject, text)
        return True
    except EmailDeliveryError as e:
        log.error("Application email '%s' to user %s failed: %s", kind, user.id, e)
        return False


DECISION_EMAIL = {"approve": "approved", "reject": "rejected", "request_info": "needs_info", "suspend": "suspended", "reinstate": "reinstated"}


# ---------------------------------------------------------------- output helpers
def document_out(d: DoctorDocument) -> dict:
    return {"id": d.id, "doc_type": d.doc_type, "doc_type_label": DOCUMENT_LABELS.get(d.doc_type, d.doc_type),
            "original_filename": d.original_filename, "content_type": d.content_type, "size_bytes": d.size_bytes,
            "uploaded_at": d.uploaded_at}


def event_out(e: DoctorApplicationEvent, include_actor_email: bool = False) -> dict:
    actor = None
    if e.actor is not None:
        actor = {"name": e.actor.full_name, "role": e.actor.role.value}
        if include_actor_email:
            actor["email"] = e.actor.email
    return {"id": e.id, "action": e.action, "from_status": e.from_status, "to_status": e.to_status, "note": e.note,
            "created_at": e.created_at, "actor": actor}


def application_out(a: DoctorApplication, *, for_admin: bool = False) -> dict:
    out = {
        "id": a.id, "status": a.status, "status_label": STATUS_LABELS.get(a.status, a.status), "status_reason": a.status_reason,
        "full_name": a.user.full_name, "email": a.user.email, "email_verified": a.user.email_verified,
        "phone": a.phone, "registration_number": a.registration_number, "medical_council": a.medical_council,
        "qualifications": a.qualifications, "years_experience": a.years_experience, "hospital": a.hospital, "city": a.city,
        "specialty": {"code": a.specialty.code, "name": a.specialty.name} if a.specialty else None,
        "source": a.source, "submitted_at": a.submitted_at, "updated_at": a.updated_at, "decided_at": a.decided_at,
        "documents": [document_out(d) for d in a.documents],
        "history": [event_out(e, include_actor_email=for_admin) for e in a.events],
        "can_edit": a.status in EDITABLE_BY_DOCTOR, "can_resubmit": a.status == "needs_info",
    }
    if for_admin:
        out["user_id"] = a.user_id
        out["account_active"] = a.user.is_active
        out["decided_by"] = {"name": a.decided_by.full_name, "email": a.decided_by.email} if a.decided_by else None
        out["allowed_actions"] = [k for k, (allowed, _, _) in TRANSITIONS.items() if a.status in allowed]
    return out


def registration_options(db: Session) -> dict:
    s = get_settings()
    return {
        "specialties": [{"code": sp.code, "name": sp.name} for sp in db.scalars(select(Specialty).order_by(Specialty.name))],
        "medical_councils": list(MEDICAL_COUNCILS),
        "document_types": [{"code": k, "label": v} for k, v in DOCUMENT_LABELS.items()],
        "accepted_file_types": sorted(ALLOWED_DOCUMENTS),
        "max_file_mb": s.doctor_document_max_mb,
        "max_files": s.doctor_document_max_files,
    }
