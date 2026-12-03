# AIRA database schema

The system of record is PostgreSQL 14 (database `aira`), accessed through SQLAlchemy 2 ORM models in `backend/app/models/`. SQLite is supported as a fallback: the models use only portable types (`JSON`, non-native enums). The schema is managed by versioned **Alembic** migrations (`backend/migrations/versions/0001`–`0006`), applied automatically at startup by `init_db`; plain-SQL copies are in `database/migrations/` and `database/schema.sql`.

```mermaid
erDiagram
  users ||--o| patients : "has profile (role=patient)"
  patients ||--o{ medical_conditions : has
  patients ||--o{ allergies : has
  patients ||--o{ medications : takes
  patients ||--o{ consultations : has
  patients ||--o{ medical_reports : uploads
  consultations ||--o{ messages : contains
  consultations ||--o{ symptoms : records
  consultations ||--o{ assessments : produces
  users ||--o{ audit_logs : performs
  users ||--o{ consultations : "reviews (doctor)"
  users ||--o{ email_otps : "verification codes"
  users ||--o| doctor_applications : "credential review (role=doctor)"
  doctor_applications ||--o{ doctor_documents : "credential files"
  doctor_applications ||--o{ doctor_application_events : "verification history"
  doctor_applications }o--o| specialties : specialisation
```

| Table | Key columns | Notes |
|---|---|---|
| `users` | id, email (unique), password_hash (bcrypt), full_name, role (patient/doctor/admin), is_active, created_at, last_login_at, **email_verified_at** | Authentication and authorization. `email_verified_at` NULL = email not confirmed (sign-in blocked) |
| `email_otps` | user_id, purpose, **code_hash** (HMAC-SHA256, never the code), attempts, created_at, expires_at, consumed_at | 6-digit email codes (migration 0005) |
| `doctor_applications` | user_id (unique), **status** (pending/approved/rejected/needs_info/suspended), phone, registration_number, medical_council (unique together), qualifications, specialty_id, years_experience, hospital, city, source, status_reason, submitted_at, decided_at, decided_by_id | Credential review; clinical access needs `approved` (migration 0006) |
| `doctor_documents` | application_id, doc_type, original_filename, stored_filename (random), content_type, size_bytes, sha256, uploaded_at | Files live privately in `backend/storage/doctor_documents/application_<id>/`, separate from patient reports |
| `doctor_application_events` | application_id, actor_id, action, from_status, to_status, note, created_at | Verification history shown to doctor and admin |
| `patients` | id, user_id (unique FK), date_of_birth, gender, phone, address, blood_group, height_cm, weight_kg, preferred_language, emergency_contact_*, smoking_status, alcohol_use, notes, **consent_data_processing, consent_share_with_doctors, consent_updated_at** | Age is computed from date of birth |
| `medical_conditions` | patient_id, name, status (active/chronic/resolved/suspected), onset_date, notes, **source** (patient/conversation/doctor/report), source_consultation_id | Medical history |
| `allergies` | patient_id, substance, reaction, severity, source, source_consultation_id | |
| `medications` | patient_id, name, dosage, frequency, start_date, end_date, active, notes, source | |
| `consultations` | patient_id, title, status (active/completed), presenting_complaint, **summary**, risk_level, language, started_at, ended_at, doctor_note, reviewed_by_id, reviewed_at | The summary is reused as patient memory |
| `messages` | consultation_id, patient_id, role (user/assistant), content, language, input_mode (text/voice), **meta JSON**, created_at | The "Conversations" entity. `meta` holds follow-ups, sources, red flags, context used and timings |
| `symptoms` | consultation_id, patient_id, name, duration, severity, onset, notes | Upserted by name for each consultation |
| `assessments` | consultation_id, patient_id, message_id, possible_conditions JSON, risk_level, red_flags JSON, reasoning, recommendations JSON, self_care JSON, when_to_seek_care JSON, sources JSON, confidence, model_name | The "AI Assessments" entity |
| `medical_reports` | patient_id, title, report_type, report_date, original_filename, stored_filename, content_type, size_bytes, extracted_text, notes | The file itself lives in `backend/storage/uploads/patient_<id>/` |
| `appointment_slots` | doctor_id (an approved doctor's user id), starts_at, ends_at, **status** (open/blocked/booked), created_at; **unique (doctor_id, starts_at)** | Times a doctor declares in My Calendar (migration 0007) |
| `appointments` | **slot_id (unique)**, patient_id, doctor_id, consultation_id (the AIRA consultation it follows, optional), starts_at, ends_at, reason, **share_records**, status (booked/completed/cancelled), cancelled_by, cancel_reason, cancelled_at, **clinical_observations** (doctor-only), **doctor_assessment**, **follow_up_instructions**, follow_up_date, notes_updated_at, completed_at | A patient's booking of one slot. The unique slot_id is the database's second guard against double booking; a cancelled appointment releases its slot (slot_id set to NULL). Doctor-authored notes are stored here, apart from AI-generated content (migration 0007) |
| `audit_logs` | user_id, action, resource_type, resource_id, ip_address, details JSON, created_at | Append-only; subject to the retention purge |
| `knowledge_documents` | doc_key, title, source_name, source_url, chunk_count, content_hash, ingested_at | Registry of the RAG knowledge base |

## Vector store (Qdrant, `backend/storage/qdrant`)

| Collection | Content | Payload |
|---|---|---|
| `medical_knowledge` | Chunks of knowledge documents (768-dimensional nomic-embed-text vectors, cosine) | doc_key, title, section, source_name, source_url, text |
| `patient_memory` | Consultation summaries and report chunks | **patient_id** (every query is filtered by it), kind, consultation_id or report_id, date, text |

## Inspecting the data

```bash
psql aira -c "\dt"
psql aira -c "select id, title, risk_level, summary from consultations order by id desc limit 5;"
```
