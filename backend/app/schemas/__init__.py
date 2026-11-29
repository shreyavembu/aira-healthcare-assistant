"""Pydantic request/response schemas."""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    date_of_birth: date | None = None
    gender: str | None = None
    preferred_language: str = "en"
    consent_data_processing: bool
    consent_share_with_doctors: bool = False


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    # Which sign-in page was used. Omitted = any account type (backwards compatible).
    portal: str | None = Field(default=None, pattern="^(patient|doctor|admin)$")


class RegisterOut(BaseModel):
    """Registration does not log the user in: they must first confirm their email with the 6-digit code."""
    verification_required: bool = True
    email: str
    email_sent: bool
    message: str


class VerifyEmailIn(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\s*\d{6}\s*$")


class ResendVerificationIn(BaseModel):
    email: EmailStr


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    email_verified: bool = False
    created_at: datetime
    patient_id: int | None = None
    # Doctors only: credential review status (pending | approved | rejected | needs_info | suspended | not_submitted)
    doctor_status: str | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- patient ----------
class PatientBase(BaseModel):
    date_of_birth: date | None = None
    gender: str | None = None
    phone: str | None = None
    address: str | None = None
    blood_group: str | None = None
    height_cm: float | None = Field(default=None, ge=20, le=280)
    weight_kg: float | None = Field(default=None, ge=1, le=500)
    city: str | None = None
    preferred_language: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    smoking_status: str | None = None
    alcohol_use: str | None = None
    notes: str | None = None


class PatientUpdate(PatientBase):
    full_name: str | None = None
    consent_share_with_doctors: bool | None = None


class PatientOut(PatientBase, ORM):
    id: int
    full_name: str
    email: str
    age: int | None
    consent_data_processing: bool
    consent_share_with_doctors: bool
    consent_updated_at: datetime | None
    created_at: datetime


# ---------- history ----------
class ConditionIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    status: str = "active"
    onset_date: date | None = None
    notes: str | None = None


class ConditionOut(ConditionIn, ORM):
    id: int
    source: str
    created_at: datetime
    duplicate_of: int | None = None  # id of the record this repeats (same medicine/condition/allergy); nothing is deleted


class AllergyIn(BaseModel):
    substance: str = Field(min_length=1, max_length=200)
    reaction: str | None = None
    severity: str | None = None


class AllergyOut(AllergyIn, ORM):
    id: int
    source: str
    created_at: datetime
    duplicate_of: int | None = None  # id of the record this repeats (same medicine/condition/allergy); nothing is deleted


class MedicationIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    dosage: str | None = None
    frequency: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    active: bool = True
    notes: str | None = None


class MedicationOut(MedicationIn, ORM):
    id: int
    source: str
    created_at: datetime
    duplicate_of: int | None = None  # id of the record this repeats (same medicine/condition/allergy); nothing is deleted


class HistoryOut(BaseModel):
    conditions: list[ConditionOut]
    allergies: list[AllergyOut]
    medications: list[MedicationOut]


# ---------- consultations ----------
class SymptomOut(ORM):
    id: int
    name: str
    duration: str | None
    severity: str | None
    onset: str | None
    notes: str | None
    created_at: datetime


class MessageOut(ORM):
    id: int
    role: str
    content: str
    language: str
    input_mode: str
    meta: dict | None
    created_at: datetime


class AssessmentOut(ORM):
    id: int
    possible_conditions: list | None
    risk_level: str
    red_flags: list | None
    reasoning: str | None
    recommendations: list | None
    self_care: list | None
    when_to_seek_care: list | None
    sources: list | None
    confidence: float | None
    model_name: str | None
    created_at: datetime


class ConsultationSummary(ORM):
    id: int
    patient_id: int
    title: str
    status: str
    presenting_complaint: str | None
    summary: str | None
    risk_level: str
    language: str
    started_at: datetime
    ended_at: datetime | None
    reviewed_at: datetime | None = None
    message_count: int = 0
    last_message_at: datetime | None = None
    last_message_preview: str | None = None


class ConsultationDetail(ConsultationSummary):
    messages: list[MessageOut]
    symptoms: list[SymptomOut]
    assessments: list[AssessmentOut]
    doctor_note: str | None
    patient_name: str | None = None
    recommendation: dict = {}


class ConsultationCreate(BaseModel):
    language: str | None = None


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    input_mode: str = "text"
    language: str | None = None


class TurnOut(BaseModel):
    """Result of one AIRA pipeline turn."""

    user_message: MessageOut
    assistant_message: MessageOut
    consultation: ConsultationSummary
    symptoms: list[SymptomOut]
    assessment: AssessmentOut | None
    history_updates: list[dict]
    recommendation: dict = {}


class DoctorNoteIn(BaseModel):
    note: str = Field(min_length=1, max_length=4000)


# ---------- reports ----------
class ReportOut(ORM):
    id: int
    patient_id: int
    title: str
    report_type: str
    report_date: date | None
    original_filename: str
    content_type: str | None
    size_bytes: int
    notes: str | None
    uploaded_at: datetime
    has_text: bool = False
    text_preview: str | None = None
    text: str | None = None  # everything aira could read from the file (shown to the patient as-is)
    values: list[dict] = []  # deterministic check of printed values vs printed ranges (services/report_values.py)


# ---------- admin ----------
class AdminUserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    role: str = Field(pattern="^(doctor|admin)$")
    # optional doctor directory profile (doctor accounts only)
    specialty_code: str | None = None
    qualifications: str | None = None
    registration_number: str | None = None
    hospital: str | None = None
    city: str | None = None


class AdminUserUpdate(BaseModel):
    is_active: bool | None = None
    role: str | None = None


class AuditOut(ORM):
    id: int
    user_id: int | None
    action: str
    resource_type: str | None
    resource_id: str | None
    ip_address: str | None
    details: dict | None
    created_at: datetime
