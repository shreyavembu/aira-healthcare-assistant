"""Doctor directory and AIRA's doctor recommendations ("referrals").

`doctors` is a DIRECTORY of real-world clinicians a patient could consult. It is separate from
`users` with role='doctor' (people who log in to AIRA to review cases); a directory entry can be
linked to such an account through `user_id`.

Every directory entry carries a verification status:
  verified   - checked by an admin against a stated source (e.g. medical council register)
  unverified - entered but not yet checked (never shown to patients as verified)
  demo       - fictional record for testing/demonstration only (always labelled in the UI)
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import utcnow

VERIFICATION_STATUSES = ("verified", "unverified", "demo")
URGENCY_LEVELS = ("routine", "soon", "urgent", "emergency")


class Specialty(Base):
    __tablename__ = "specialties"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200))
    specialty_id: Mapped[int] = mapped_column(ForeignKey("specialties.id", ondelete="RESTRICT"), index=True)
    qualifications: Mapped[str | None] = mapped_column(String(300))
    registration_number: Mapped[str | None] = mapped_column(String(100))  # e.g. medical council registration, used for verification
    hospital: Mapped[str | None] = mapped_column(String(300))
    address: Mapped[str | None] = mapped_column(String(400))
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    state: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(255))
    consultation_info: Mapped[str | None] = mapped_column(Text)  # timings, fees, appointment process
    languages: Mapped[str | None] = mapped_column(String(200))
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified", index=True)
    verification_source: Mapped[str | None] = mapped_column(String(500))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    specialty: Mapped["Specialty"] = relationship()


class Referral(Base):
    """AIRA's recommendation to see a type of doctor during a consultation (a suggestion, not a diagnosis)."""

    __tablename__ = "referrals"

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(ForeignKey("consultations.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    assessment_id: Mapped[int | None] = mapped_column(Integer)
    specialty_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id", ondelete="SET NULL"))
    urgency: Mapped[str] = mapped_column(String(20))  # routine | soon | urgent | emergency
    reason: Mapped[str] = mapped_column(Text)
    basis: Mapped[dict | None] = mapped_column(JSON)  # which symptoms/conditions/rules led to the suggestion
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    specialty: Mapped["Specialty | None"] = relationship()
