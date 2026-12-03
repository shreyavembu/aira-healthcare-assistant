"""Appointments between patients and approved doctors.

AppointmentSlot  - a period a doctor has declared (open, blocked by the doctor, or booked).
Appointment      - a patient's booking of one slot.

Double booking is prevented twice:
  1. booking claims the slot with a conditional UPDATE ("only if it is still open"), and
  2. appointments.slot_id is UNIQUE. A cancelled appointment releases its slot by setting slot_id to NULL
     (its own starts_at/ends_at keep the history), so the same slot can be booked again later.
A doctor cannot declare two slots that start at the same time (unique doctor_id + starts_at).
"""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import utcnow

SLOT_STATUSES = ("open", "blocked", "booked")
APPOINTMENT_STATUSES = ("booked", "completed", "cancelled")


class AppointmentSlot(Base):
    __tablename__ = "appointment_slots"
    __table_args__ = (UniqueConstraint("doctor_id", "starts_at", name="uq_slot_doctor_start"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)  # an approved doctor account
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # open | blocked | booked
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    appointment: Mapped["Appointment | None"] = relationship(back_populates="slot", uselist=False)


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int | None] = mapped_column(ForeignKey("appointment_slots.id", ondelete="SET NULL"), unique=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    consultation_id: Mapped[int | None] = mapped_column(ForeignKey("consultations.id", ondelete="SET NULL"))  # AIRA consultation it follows
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(Text)  # in the patient's own words
    # explicit, per-appointment consent to show this doctor the patient's AIRA consultations and reports
    share_records: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="booked", index=True)  # booked | completed | cancelled
    cancelled_by: Mapped[str | None] = mapped_column(String(20))  # patient | doctor
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Doctor-authored clinical notes (kept apart from AI-generated content).
    clinical_observations: Mapped[str | None] = mapped_column(Text)   # visible to doctors only
    doctor_assessment: Mapped[str | None] = mapped_column(Text)       # shared with the patient
    follow_up_instructions: Mapped[str | None] = mapped_column(Text)  # shared with the patient
    follow_up_date: Mapped[date | None] = mapped_column(Date)         # recommended date for a follow-up visit
    notes_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    slot: Mapped["AppointmentSlot | None"] = relationship(back_populates="appointment")
    patient: Mapped["Patient"] = relationship()  # noqa: F821
    doctor: Mapped["User"] = relationship(foreign_keys=[doctor_id])  # noqa: F821
    consultation: Mapped["Consultation | None"] = relationship()  # noqa: F821
