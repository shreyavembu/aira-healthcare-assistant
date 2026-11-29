import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.auth.security import create_access_token, verify_password
from app.config import get_settings
from app.database import get_db
from app.models import Role, User
from app.models._common import utcnow
from app.schemas import LoginIn, RegisterIn, RegisterOut, ResendVerificationIn, TokenOut, UserOut, VerifyEmailIn
from app.services.accounts import AccountError, create_patient_account
from app.services.audit import audit
from app.services.doctor_onboarding import IncomingDocument, OnboardingError, create_doctor_account, notify
from app.services.email import EmailDeliveryError
from app.services.otp import OtpError, send_verification_code, verify_otp

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("aira.auth")


def user_out(user: User) -> UserOut:
    out = UserOut.model_validate(user)
    out.role = user.role.value
    out.patient_id = user.patient.id if user.patient else None
    out.doctor_status = user.doctor_status
    return out


def _find_user(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))


def _try_send_code(db: Session, user: User, request: Request | None) -> tuple[bool, str | None]:
    """Send a verification code. Returns (sent, reason_if_not_sent). Never raises: the caller decides what to tell the user."""
    try:
        send_verification_code(db, user)
    except OtpError as e:  # resend limits: a recent code is still valid
        return False, str(e)
    except EmailDeliveryError as e:
        log.error("Verification email to user %s failed: %s", user.id, e)
        audit(db, "auth.verification_email_failed", user, "user", user.id, request, {"error": str(e)})
        return False, "We could not send the email right now. Please try again shortly."
    audit(db, "auth.verification_code_sent", user, "user", user.id, request)
    return True, None


@router.post("/register", response_model=RegisterOut, status_code=201)
@router.post("/register/patient", response_model=RegisterOut, status_code=201)
def register(data: RegisterIn, request: Request, db: Session = Depends(get_db)):
    """Self-registration creates a patient account. Doctor/admin accounts are created by an admin.

    The account is created unverified and a 6-digit code is emailed; the user is logged in
    only after confirming the code at /auth/verify-email.
    """
    try:  # users + patients + consent_records are inserted in ONE transaction (services/accounts.py)
        user = create_patient_account(
            db, email=data.email, password=data.password, full_name=data.full_name,
            consent_data_processing=data.consent_data_processing, consent_share_with_doctors=data.consent_share_with_doctors,
            date_of_birth=data.date_of_birth, gender=data.gender, preferred_language=data.preferred_language,
        )
    except AccountError as e:
        raise HTTPException(e.status_code, str(e))
    audit(db, "auth.register", user, "user", user.id, request)
    sent, reason = _try_send_code(db, user, request)
    message = (f"We sent a 6-digit code to {user.email}. Enter it to activate your account." if sent
               else "Your account was created, but the code could not be sent. Use 'resend code' to try again.")
    return RegisterOut(email=user.email, email_sent=sent, message=message)


_email = TypeAdapter(EmailStr)


@router.post("/register/doctor", response_model=RegisterOut, status_code=201)
async def register_doctor(
    request: Request,
    full_name: str = Form(..., max_length=200),
    email: str = Form(..., max_length=255),
    password: str = Form(..., min_length=8, max_length=128),
    phone: str = Form(..., max_length=30),
    registration_number: str = Form(..., max_length=60),
    medical_council: str = Form(..., max_length=150),
    qualifications: str = Form(..., max_length=300),
    specialty_code: str = Form(..., max_length=50),
    years_experience: int = Form(..., ge=0, le=70),
    hospital: str | None = Form(None, max_length=300),
    city: str | None = Form(None, max_length=100),
    declaration: bool = Form(...),
    document_types: list[str] = Form(...),
    documents: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    """Doctor self-registration ("AIRA for doctors"): account + credential application + documents, in one transaction.

    The doctor then confirms their email with a 6-digit code. Clinical features stay locked until an AIRA
    administrator approves the application (a separate check from email verification).
    """
    if not declaration:
        raise HTTPException(422, "Please confirm that the information and documents you provided are accurate.")
    try:
        email = str(_email.validate_python(email.strip()))
    except ValidationError:
        raise HTTPException(422, "Enter a valid email address.")
    if len(document_types) != len(documents):
        raise HTTPException(422, "Each uploaded document needs a document type.")
    limit = get_settings().doctor_document_max_mb * 1024 * 1024
    incoming = []
    for doc_type, f in zip(document_types, documents):
        data = await f.read(limit + 1)  # read at most one byte over the limit; the size check happens in the service
        incoming.append(IncomingDocument(doc_type=doc_type, filename=f.filename or "document", data=data))
    try:
        user = create_doctor_account(db, email=email, password=password, full_name=full_name, phone=phone,
                                     registration_number=registration_number, medical_council=medical_council,
                                     qualifications=qualifications, specialty_code=specialty_code, years_experience=years_experience,
                                     documents=incoming, hospital=hospital, city=city)
    except (OnboardingError, AccountError) as e:
        raise HTTPException(e.status_code, str(e))
    audit(db, "auth.register_doctor", user, "doctor_application", user.doctor_application.id, request,
          {"documents": len(incoming)})
    sent, _ = _try_send_code(db, user, request)
    message = (f"We sent a 6-digit code to {user.email}. Confirm your email, then an AIRA administrator will review your application."
               if sent else "Your application was received, but the code could not be sent. Use 'resend code' to try again.")
    return RegisterOut(email=user.email, email_sent=sent, message=message)


@router.post("/verify-email", response_model=TokenOut)
def verify_email(data: VerifyEmailIn, request: Request, db: Session = Depends(get_db)):
    """Confirm the 6-digit code. On success the email is marked verified and the user is logged in."""
    user = _find_user(db, data.email)
    if user is None:
        raise HTTPException(400, {"code": "otp_missing", "message": "No active code. Please request a new one."})
    if user.email_verified:
        raise HTTPException(409, {"code": "already_verified", "message": "This email is already verified. Please sign in."})
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been disabled")
    try:
        verify_otp(db, user, data.code)
    except OtpError as e:
        audit(db, "auth.verification_failed", user, "user", user.id, request, {"reason": e.code})
        raise HTTPException(e.status_code, {"code": e.code, "message": str(e)})
    now = utcnow()
    user.email_verified_at = now
    user.last_login_at = now
    db.commit()
    audit(db, "auth.email_verified", user, "user", user.id, request)
    if user.role == Role.doctor and user.doctor_application is not None and user.doctor_application.status == "pending":
        notify(user, "received")  # application confirmation, once the email address is proven
    return TokenOut(access_token=create_access_token(user.id, user.role.value), user=user_out(user))


@router.post("/resend-verification")
def resend_verification(data: ResendVerificationIn, request: Request, db: Session = Depends(get_db)):
    generic = {"message": "If an unverified account exists for this email, a new code has been sent."}
    user = _find_user(db, data.email)
    if user is None or user.email_verified or not user.is_active:
        return generic
    try:
        send_verification_code(db, user)
    except OtpError as e:
        raise HTTPException(e.status_code, {"code": e.code, "message": str(e), "retry_after": e.retry_after})
    except EmailDeliveryError as e:
        log.error("Verification email to user %s failed: %s", user.id, e)
        raise HTTPException(503, {"code": "email_unavailable", "message": "We could not send the email right now. Please try again shortly."})
    audit(db, "auth.verification_code_sent", user, "user", user.id, request, {"via": "resend"})
    return generic


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = _find_user(db, data.email)
    if not user or not verify_password(data.password, user.password_hash):
        audit(db, "auth.login_failed", None, "user", None, request, {"email": data.email.lower()})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been disabled")
    if data.portal and data.portal != user.role.value:
        # Checked only after the password is correct, so it reveals nothing to someone guessing emails.
        names = {"patient": "patient sign-in", "doctor": "doctor sign-in (AIRA for doctors)", "admin": "administrator sign-in"}
        audit(db, "auth.login_wrong_portal", user, "user", user.id, request, {"portal": data.portal})
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "wrong_portal", "role": user.role.value,
                                                        "message": f"This is a {user.role.value} account. Please use the {names[user.role.value]}."})
    if not user.email_verified:
        # Correct password but email not confirmed yet (new account, or an account that existed before
        # email verification was introduced). Send a code and tell the client to show the verification step.
        sent, reason = _try_send_code(db, user, request)
        audit(db, "auth.login_unverified", user, "user", user.id, request)
        message = ("Please verify your email first. We sent a 6-digit code to your inbox." if sent
                   else f"Please verify your email first. {reason}")
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "email_not_verified", "message": message,
                                                        "email": user.email, "email_sent": sent})
    user.last_login_at = utcnow()
    db.commit()
    audit(db, "auth.login", user, "user", user.id, request)
    return TokenOut(access_token=create_access_token(user.id, user.role.value), user=user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_out(user)
