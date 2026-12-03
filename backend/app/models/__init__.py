"""SQLAlchemy ORM models. Portable across PostgreSQL and SQLite (JSON columns via sqlalchemy.JSON)."""
from app.models.user import EmailOTP, Role, User
from app.models.patient import ConsentRecord, Patient
from app.models.clinical import Allergy, MedicalCondition, Medication
from app.models.consultation import Assessment, Consultation, Message, Symptom
from app.models.report import MedicalReport
from app.models.audit import AuditLog
from app.models.knowledge import KnowledgeDocument
from app.models.doctor import Doctor, Referral, Specialty
from app.models.doctor_application import DoctorApplication, DoctorApplicationEvent, DoctorDocument
from app.models.appointment import Appointment, AppointmentSlot

__all__ = [
    "Role", "User", "EmailOTP", "Patient", "ConsentRecord", "MedicalCondition", "Allergy", "Medication",
    "Consultation", "Message", "Symptom", "Assessment", "MedicalReport", "AuditLog",
    "KnowledgeDocument", "Specialty", "Doctor", "Referral",
    "DoctorApplication", "DoctorDocument", "DoctorApplicationEvent", "AppointmentSlot", "Appointment",
]
