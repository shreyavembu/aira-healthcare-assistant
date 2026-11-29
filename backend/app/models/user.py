import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import utcnow


class Role(str, enum.Enum):
    patient = "patient"
    doctor = "doctor"
    admin = "admin"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, length=20), default=Role.patient)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when the user proves they own the email address (6-digit code). NULL = not verified yet.
    # This is ONLY about the email address; a doctor's medical credentials are verified separately.
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    patient: Mapped["Patient | None"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")  # noqa: F821
    doctor_application: Mapped["DoctorApplication | None"] = relationship(  # noqa: F821
        back_populates="user", uselist=False, foreign_keys="DoctorApplication.user_id", cascade="all, delete-orphan")

    @property
    def doctor_status(self) -> str | None:
        """Credential status of a doctor account (None for patients/admins; 'not_submitted' if no application exists)."""
        if self.role != Role.doctor:
            return None
        return self.doctor_application.status if self.doctor_application else "not_submitted"

    @property
    def is_approved_doctor(self) -> bool:
        return self.role == Role.doctor and self.doctor_status == "approved"

    email_otps: Mapped[list["EmailOTP"]] = relationship(back_populates="user", cascade="all, delete-orphan", passive_deletes=True)


class EmailOTP(Base):
    """A one-time 6-digit code sent by email. Only a keyed hash of the code is stored, never the code itself."""

    __tablename__ = "email_otps"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(30), default="email_verification")
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # used, or superseded by a newer code

    user: Mapped["User"] = relationship(back_populates="email_otps")
