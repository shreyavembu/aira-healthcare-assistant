from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import utcnow


class Patient(Base):
    """Patient profile. One-to-one with a User whose role is 'patient'."""

    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(30))
    phone: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(100))  # used to match nearby doctors in the directory
    blood_group: Mapped[str | None] = mapped_column(String(5))
    height_cm: Mapped[float | None] = mapped_column(Float)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    preferred_language: Mapped[str] = mapped_column(String(10), default="en")
    emergency_contact_name: Mapped[str | None] = mapped_column(String(200))
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(40))
    smoking_status: Mapped[str | None] = mapped_column(String(40))
    alcohol_use: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)

    # Consent management
    consent_data_processing: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_share_with_doctors: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user: Mapped["User"] = relationship(back_populates="patient")  # noqa: F821
    conditions: Mapped[list["MedicalCondition"]] = relationship(back_populates="patient", cascade="all, delete-orphan")  # noqa: F821
    allergies: Mapped[list["Allergy"]] = relationship(back_populates="patient", cascade="all, delete-orphan")  # noqa: F821
    medications: Mapped[list["Medication"]] = relationship(back_populates="patient", cascade="all, delete-orphan")  # noqa: F821
    consultations: Mapped[list["Consultation"]] = relationship(back_populates="patient", cascade="all, delete-orphan")  # noqa: F821
    reports: Mapped[list["MedicalReport"]] = relationship(back_populates="patient", cascade="all, delete-orphan")  # noqa: F821
    consents: Mapped[list["ConsentRecord"]] = relationship(cascade="all, delete-orphan", order_by="ConsentRecord.id")

    @property
    def age(self) -> int | None:
        if not self.date_of_birth:
            return None
        today = date.today()
        dob = self.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


class ConsentRecord(Base):
    """Append-only history of a patient's consent decisions (who agreed to what, when, and how)."""

    __tablename__ = "consent_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    consent_type: Mapped[str] = mapped_column(String(50))  # data_processing | share_with_doctors
    granted: Mapped[bool] = mapped_column(Boolean)
    recorded_via: Mapped[str] = mapped_column(String(30))  # registration | profile
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
