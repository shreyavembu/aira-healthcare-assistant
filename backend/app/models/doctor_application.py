"""Doctor onboarding: a doctor's application to use AIRA's clinical features, its documents and its history.

This is SEPARATE from email verification (users.email_verified_at): a doctor must both confirm their email
AND have this application approved by an AIRA administrator before any clinical doctor feature works.

Approval means an AIRA administrator reviewed the submitted registration details and documents. AIRA is not
connected to any official medical council register, so approval is not an authoritative registry check.

Status lifecycle:
    pending  --approve-->  approved  --suspend-->  suspended  --reinstate-->  approved
    pending  --reject--->  rejected  (final)
    pending  --request info-->  needs_info  --doctor resubmits-->  pending
    needs_info --reject--> rejected
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._common import utcnow

APPLICATION_STATUSES = ("pending", "approved", "rejected", "needs_info", "suspended")
DOCUMENT_TYPES = ("registration_certificate", "degree_certificate", "identity_proof", "other")


class DoctorApplication(Base):
    __tablename__ = "doctor_applications"
    __table_args__ = (UniqueConstraint("medical_council", "registration_number", name="uq_doctor_app_council_regno"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    phone: Mapped[str | None] = mapped_column(String(30))
    registration_number: Mapped[str | None] = mapped_column(String(50))  # normalised: upper case, no spaces
    medical_council: Mapped[str | None] = mapped_column(String(150))
    qualifications: Mapped[str | None] = mapped_column(String(300))
    specialty_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id", ondelete="SET NULL"))
    years_experience: Mapped[int | None] = mapped_column(Integer)
    hospital: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(30), default="self_registration")  # self_registration | admin_created | migration
    status_reason: Mapped[str | None] = mapped_column(Text)  # latest rejection reason / information request / suspension reason
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    user: Mapped["User"] = relationship(foreign_keys=[user_id], back_populates="doctor_application")  # noqa: F821
    decided_by: Mapped["User | None"] = relationship(foreign_keys=[decided_by_id])  # noqa: F821
    specialty: Mapped["Specialty | None"] = relationship()  # noqa: F821
    documents: Mapped[list["DoctorDocument"]] = relationship(back_populates="application", cascade="all, delete-orphan",
                                                             order_by="DoctorDocument.uploaded_at")
    events: Mapped[list["DoctorApplicationEvent"]] = relationship(back_populates="application", cascade="all, delete-orphan",
                                                                  order_by="DoctorApplicationEvent.id")


class DoctorDocument(Base):
    """A credential document. The file lives in private storage (AIRA_DOCTOR_DOCUMENT_DIR), never in a public folder,
    and is kept apart from patients' medical reports, which are read by the AI."""

    __tablename__ = "doctor_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("doctor_applications.id", ondelete="CASCADE"), index=True)
    doc_type: Mapped[str] = mapped_column(String(40))
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_filename: Mapped[str] = mapped_column(String(100))  # random name; the original name is never used on disk
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["DoctorApplication"] = relationship(back_populates="documents")


class DoctorApplicationEvent(Base):
    """Verification history: every submission, decision and document upload, with who did it and why."""

    __tablename__ = "doctor_application_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("doctor_applications.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(40))  # submitted, resubmitted, document_added, approved, rejected, info_requested, suspended, reinstated
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["DoctorApplication"] = relationship(back_populates="events")
    actor: Mapped["User | None"] = relationship()  # noqa: F821
