from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import utcnow

RISK_LEVELS = ["unknown", "low", "moderate", "high", "emergency"]


class Consultation(Base):
    __tablename__ = "consultations"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="New consultation")
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | completed
    presenting_complaint: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    risk_level: Mapped[str] = mapped_column(String(20), default="unknown")
    language: Mapped[str] = mapped_column(String(10), default="en")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # set when a patient continues an earlier conversation

    # Doctor review (role-based prototype feature)
    doctor_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    patient: Mapped["Patient"] = relationship(back_populates="consultations")  # noqa: F821
    messages: Mapped[list["Message"]] = relationship(back_populates="consultation", cascade="all, delete-orphan", order_by="Message.id")
    symptoms: Mapped[list["Symptom"]] = relationship(back_populates="consultation", cascade="all, delete-orphan", order_by="Symptom.id")
    assessments: Mapped[list["Assessment"]] = relationship(back_populates="consultation", cascade="all, delete-orphan", order_by="Assessment.id")


class Message(Base):
    """One conversation turn (the dean's 'Conversations' entity)."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(ForeignKey("consultations.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(10), default="en")
    input_mode: Mapped[str] = mapped_column(String(10), default="text")  # text | voice
    meta: Mapped[dict | None] = mapped_column(JSON)  # follow-ups, sources, safety flags, timings…
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    consultation: Mapped["Consultation"] = relationship(back_populates="messages")


class Symptom(Base):
    __tablename__ = "symptoms"

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(ForeignKey("consultations.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    duration: Mapped[str | None] = mapped_column(String(100))
    severity: Mapped[str | None] = mapped_column(String(50))
    onset: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    consultation: Mapped["Consultation"] = relationship(back_populates="symptoms")


class Assessment(Base):
    """AI-assisted health assessment produced during a consultation."""

    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(ForeignKey("consultations.id", ondelete="CASCADE"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[int | None] = mapped_column(Integer)
    possible_conditions: Mapped[list | None] = mapped_column(JSON)  # [{name, likelihood, rationale}]
    risk_level: Mapped[str] = mapped_column(String(20), default="low")
    red_flags: Mapped[list | None] = mapped_column(JSON)  # deterministic safety findings
    reasoning: Mapped[str | None] = mapped_column(Text)
    recommendations: Mapped[list | None] = mapped_column(JSON)
    self_care: Mapped[list | None] = mapped_column(JSON)
    when_to_seek_care: Mapped[list | None] = mapped_column(JSON)
    sources: Mapped[list | None] = mapped_column(JSON)  # RAG citations
    confidence: Mapped[float | None] = mapped_column(Float)
    model_name: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    consultation: Mapped["Consultation"] = relationship(back_populates="assessments")
