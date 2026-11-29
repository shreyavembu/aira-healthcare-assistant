"""6-digit one-time codes for email verification.

Rules (all configurable in app/config.py):
  - a code is valid for AIRA_OTP_TTL_MINUTES (10) and can be used once;
  - only the newest code works: issuing a new one retires older unused codes;
  - AIRA_OTP_MAX_ATTEMPTS (5) wrong guesses lock the code; the user must request a new one;
  - a new code can be requested at most once per AIRA_OTP_RESEND_COOLDOWN_SECONDS (60),
    and at most AIRA_OTP_MAX_PER_HOUR (5) times per hour.

The code itself is never stored: only an HMAC-SHA256 of it, keyed with the server secret,
so a database leak does not reveal usable codes.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import EmailOTP, User
from app.models._common import utcnow
from app.services.email import send_email

EMAIL_VERIFICATION = "email_verification"


class OtpError(ValueError):
    def __init__(self, message: str, status_code: int = 400, code: str = "otp_invalid", retry_after: int | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.retry_after = retry_after


def _aware(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC so comparisons work on both databases."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hash(user_id: int, purpose: str, code: str) -> str:
    key = get_settings().secret_key.encode()
    return hmac.new(key, f"{user_id}:{purpose}:{code}".encode(), hashlib.sha256).hexdigest()


def issue_otp(db: Session, user: User, purpose: str = EMAIL_VERIFICATION) -> str:
    """Create a new code for `user` (enforcing the resend limits), commit it, and return the plain code."""
    s = get_settings()
    now = utcnow()
    latest = db.scalar(select(EmailOTP).where(EmailOTP.user_id == user.id, EmailOTP.purpose == purpose)
                       .order_by(EmailOTP.created_at.desc(), EmailOTP.id.desc()).limit(1))
    if latest is not None:
        wait = s.otp_resend_cooldown_seconds - int((now - _aware(latest.created_at)).total_seconds())
        if wait > 0:
            raise OtpError(f"Please wait {wait} seconds before requesting a new code.", 429, "otp_cooldown", wait)
    recent = db.scalar(select(func.count(EmailOTP.id)).where(
        EmailOTP.user_id == user.id, EmailOTP.purpose == purpose, EmailOTP.created_at > now - timedelta(hours=1))) or 0
    if recent >= s.otp_max_per_hour:
        raise OtpError("Too many codes requested. Please try again in an hour.", 429, "otp_rate_limited", 3600)

    db.execute(update(EmailOTP).where(EmailOTP.user_id == user.id, EmailOTP.purpose == purpose,
                                      EmailOTP.consumed_at.is_(None)).values(consumed_at=now))
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(EmailOTP(user_id=user.id, purpose=purpose, code_hash=_hash(user.id, purpose, code), attempts=0,
                    created_at=now, expires_at=now + timedelta(minutes=s.otp_ttl_minutes)))
    db.commit()
    return code


def verify_otp(db: Session, user: User, code: str, purpose: str = EMAIL_VERIFICATION) -> None:
    """Check `code` against the user's newest active code. Raises OtpError if it is wrong, expired or locked."""
    s = get_settings()
    now = utcnow()
    otp = db.scalar(select(EmailOTP).where(EmailOTP.user_id == user.id, EmailOTP.purpose == purpose,
                                           EmailOTP.consumed_at.is_(None))
                    .order_by(EmailOTP.created_at.desc(), EmailOTP.id.desc()).limit(1))
    if otp is None:
        raise OtpError("No active code. Please request a new one.", 400, "otp_missing")
    if _aware(otp.expires_at) <= now:
        raise OtpError("This code has expired. Please request a new one.", 400, "otp_expired")
    if otp.attempts >= s.otp_max_attempts:
        raise OtpError("Too many incorrect attempts. Please request a new code.", 429, "otp_locked")
    if not hmac.compare_digest(otp.code_hash, _hash(user.id, purpose, code.strip())):
        otp.attempts += 1
        db.commit()
        left = s.otp_max_attempts - otp.attempts
        if left <= 0:
            raise OtpError("Too many incorrect attempts. Please request a new code.", 429, "otp_locked")
        raise OtpError(f"Incorrect code. {left} attempt{'s' if left != 1 else ''} left.", 400, "otp_invalid")
    otp.consumed_at = now


def send_verification_code(db: Session, user: User) -> None:
    """Issue a code and email it. Raises OtpError (rate limits) or EmailDeliveryError (mail server)."""
    code = issue_otp(db, user, EMAIL_VERIFICATION)
    minutes = get_settings().otp_ttl_minutes
    send_email(
        user.email,
        "Your AIRA verification code",
        f"Hello {user.full_name},\n\n"
        f"Your AIRA verification code is: {code}\n\n"
        f"It expires in {minutes} minutes and can be used once. If you did not create an AIRA account, "
        f"you can ignore this email.\n\n"
        f"AIRA, AI Interactive Medical Assistant (academic prototype, not a medical device)",
    )
