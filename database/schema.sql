-- =====================================================================
-- AIRA database schema (PostgreSQL) — GENERATED FILE, do not edit by hand.
-- Source of truth: backend/app/models/*.py (SQLAlchemy).
-- Regenerate with: cd backend && .venv/bin/python -m scripts.export_sql
-- To CHANGE the schema, add an Alembic migration (see database/README.md);
-- this file shows the result of applying every migration in database/migrations/.
-- =====================================================================

-- Table: knowledge_documents
CREATE TABLE knowledge_documents (
	id SERIAL NOT NULL, 
	doc_key VARCHAR(200) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	source_name VARCHAR(200), 
	source_url VARCHAR(500), 
	chunk_count INTEGER NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	ingested_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (doc_key)
);

-- Table: specialties
CREATE TABLE specialties (
	id SERIAL NOT NULL, 
	code VARCHAR(50) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	description TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);

-- Table: users
CREATE TABLE users (
	id SERIAL NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	full_name VARCHAR(200) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_login_at TIMESTAMP WITH TIME ZONE, 
	email_verified_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_users_email ON users (email);

-- Table: appointment_slots
CREATE TABLE appointment_slots (
	id SERIAL NOT NULL, 
	doctor_id INTEGER NOT NULL, 
	starts_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	ends_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_slot_doctor_start UNIQUE (doctor_id, starts_at), 
	FOREIGN KEY(doctor_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_appointment_slots_doctor_id ON appointment_slots (doctor_id);
CREATE INDEX ix_appointment_slots_starts_at ON appointment_slots (starts_at);
CREATE INDEX ix_appointment_slots_status ON appointment_slots (status);

-- Table: audit_logs
CREATE TABLE audit_logs (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	action VARCHAR(80) NOT NULL, 
	resource_type VARCHAR(50), 
	resource_id VARCHAR(50), 
	ip_address VARCHAR(64), 
	details JSON, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_audit_logs_action ON audit_logs (action);
CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);
CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id);

-- Table: doctor_applications
CREATE TABLE doctor_applications (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	phone VARCHAR(30), 
	registration_number VARCHAR(50), 
	medical_council VARCHAR(150), 
	qualifications VARCHAR(300), 
	specialty_id INTEGER, 
	years_experience INTEGER, 
	hospital VARCHAR(300), 
	city VARCHAR(100), 
	source VARCHAR(30) NOT NULL, 
	status_reason TEXT, 
	submitted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	decided_at TIMESTAMP WITH TIME ZONE, 
	decided_by_id INTEGER, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_doctor_app_council_regno UNIQUE (medical_council, registration_number), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(specialty_id) REFERENCES specialties (id) ON DELETE SET NULL, 
	FOREIGN KEY(decided_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_doctor_applications_status ON doctor_applications (status);

-- Table: doctors
CREATE TABLE doctors (
	id SERIAL NOT NULL, 
	full_name VARCHAR(200) NOT NULL, 
	specialty_id INTEGER NOT NULL, 
	qualifications VARCHAR(300), 
	registration_number VARCHAR(100), 
	hospital VARCHAR(300), 
	address VARCHAR(400), 
	city VARCHAR(100), 
	state VARCHAR(100), 
	phone VARCHAR(50), 
	email VARCHAR(255), 
	consultation_info TEXT, 
	languages VARCHAR(200), 
	verification_status VARCHAR(20) NOT NULL, 
	verification_source VARCHAR(500), 
	verified_at TIMESTAMP WITH TIME ZONE, 
	verified_by_id INTEGER, 
	user_id INTEGER, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(specialty_id) REFERENCES specialties (id) ON DELETE RESTRICT, 
	FOREIGN KEY(verified_by_id) REFERENCES users (id) ON DELETE SET NULL, 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_doctors_city ON doctors (city);
CREATE INDEX ix_doctors_specialty_id ON doctors (specialty_id);
CREATE INDEX ix_doctors_verification_status ON doctors (verification_status);

-- Table: email_otps
CREATE TABLE email_otps (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	purpose VARCHAR(30) NOT NULL, 
	code_hash VARCHAR(64) NOT NULL, 
	attempts INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	consumed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_email_otps_user_id ON email_otps (user_id);

-- Table: patients
CREATE TABLE patients (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	date_of_birth DATE, 
	gender VARCHAR(30), 
	phone VARCHAR(40), 
	address VARCHAR(300), 
	city VARCHAR(100), 
	blood_group VARCHAR(5), 
	height_cm FLOAT, 
	weight_kg FLOAT, 
	preferred_language VARCHAR(10) NOT NULL, 
	emergency_contact_name VARCHAR(200), 
	emergency_contact_phone VARCHAR(40), 
	smoking_status VARCHAR(40), 
	alcohol_use VARCHAR(40), 
	notes TEXT, 
	consent_data_processing BOOLEAN NOT NULL, 
	consent_share_with_doctors BOOLEAN NOT NULL, 
	consent_updated_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

-- Table: allergies
CREATE TABLE allergies (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	substance VARCHAR(200) NOT NULL, 
	reaction VARCHAR(300), 
	severity VARCHAR(30), 
	source VARCHAR(30) NOT NULL, 
	source_consultation_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);
CREATE INDEX ix_allergies_patient_id ON allergies (patient_id);

-- Table: consent_records
CREATE TABLE consent_records (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	consent_type VARCHAR(50) NOT NULL, 
	granted BOOLEAN NOT NULL, 
	recorded_via VARCHAR(30) NOT NULL, 
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);
CREATE INDEX ix_consent_records_patient_id ON consent_records (patient_id);

-- Table: consultations
CREATE TABLE consultations (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	presenting_complaint TEXT, 
	summary TEXT, 
	risk_level VARCHAR(20) NOT NULL, 
	language VARCHAR(10) NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	ended_at TIMESTAMP WITH TIME ZONE, 
	reopened_at TIMESTAMP WITH TIME ZONE, 
	doctor_note TEXT, 
	reviewed_by_id INTEGER, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewed_by_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_consultations_patient_id ON consultations (patient_id);

-- Table: doctor_application_events
CREATE TABLE doctor_application_events (
	id SERIAL NOT NULL, 
	application_id INTEGER NOT NULL, 
	actor_id INTEGER, 
	action VARCHAR(40) NOT NULL, 
	from_status VARCHAR(20), 
	to_status VARCHAR(20), 
	note TEXT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES doctor_applications (id) ON DELETE CASCADE, 
	FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_doctor_application_events_application_id ON doctor_application_events (application_id);

-- Table: doctor_documents
CREATE TABLE doctor_documents (
	id SERIAL NOT NULL, 
	application_id INTEGER NOT NULL, 
	doc_type VARCHAR(40) NOT NULL, 
	original_filename VARCHAR(255) NOT NULL, 
	stored_filename VARCHAR(100) NOT NULL, 
	content_type VARCHAR(100) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	uploaded_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES doctor_applications (id) ON DELETE CASCADE
);
CREATE INDEX ix_doctor_documents_application_id ON doctor_documents (application_id);

-- Table: medical_conditions
CREATE TABLE medical_conditions (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	onset_date DATE, 
	notes TEXT, 
	source VARCHAR(30) NOT NULL, 
	source_consultation_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);
CREATE INDEX ix_medical_conditions_patient_id ON medical_conditions (patient_id);

-- Table: medical_reports
CREATE TABLE medical_reports (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	report_type VARCHAR(50) NOT NULL, 
	report_date DATE, 
	original_filename VARCHAR(255) NOT NULL, 
	stored_filename VARCHAR(255) NOT NULL, 
	content_type VARCHAR(100), 
	size_bytes INTEGER NOT NULL, 
	extracted_text TEXT, 
	notes TEXT, 
	uploaded_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);
CREATE INDEX ix_medical_reports_patient_id ON medical_reports (patient_id);

-- Table: medications
CREATE TABLE medications (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	dosage VARCHAR(100), 
	frequency VARCHAR(100), 
	start_date DATE, 
	end_date DATE, 
	active BOOLEAN NOT NULL, 
	notes TEXT, 
	source VARCHAR(30) NOT NULL, 
	source_consultation_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);
CREATE INDEX ix_medications_patient_id ON medications (patient_id);

-- Table: appointments
CREATE TABLE appointments (
	id SERIAL NOT NULL, 
	slot_id INTEGER, 
	patient_id INTEGER NOT NULL, 
	doctor_id INTEGER NOT NULL, 
	consultation_id INTEGER, 
	starts_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	ends_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reason TEXT, 
	share_records BOOLEAN NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	cancelled_by VARCHAR(20), 
	cancel_reason TEXT, 
	cancelled_at TIMESTAMP WITH TIME ZONE, 
	clinical_observations TEXT, 
	doctor_assessment TEXT, 
	follow_up_instructions TEXT, 
	follow_up_date DATE, 
	notes_updated_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slot_id), 
	FOREIGN KEY(slot_id) REFERENCES appointment_slots (id) ON DELETE SET NULL, 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(doctor_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(consultation_id) REFERENCES consultations (id) ON DELETE SET NULL
);
CREATE INDEX ix_appointments_doctor_id ON appointments (doctor_id);
CREATE INDEX ix_appointments_patient_id ON appointments (patient_id);
CREATE INDEX ix_appointments_starts_at ON appointments (starts_at);
CREATE INDEX ix_appointments_status ON appointments (status);

-- Table: assessments
CREATE TABLE assessments (
	id SERIAL NOT NULL, 
	consultation_id INTEGER NOT NULL, 
	patient_id INTEGER NOT NULL, 
	message_id INTEGER, 
	possible_conditions JSON, 
	risk_level VARCHAR(20) NOT NULL, 
	red_flags JSON, 
	reasoning TEXT, 
	recommendations JSON, 
	self_care JSON, 
	when_to_seek_care JSON, 
	sources JSON, 
	confidence FLOAT, 
	model_name VARCHAR(100), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(consultation_id) REFERENCES consultations (id) ON DELETE CASCADE, 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);
CREATE INDEX ix_assessments_consultation_id ON assessments (consultation_id);
CREATE INDEX ix_assessments_patient_id ON assessments (patient_id);

-- Table: messages
CREATE TABLE messages (
	id SERIAL NOT NULL, 
	consultation_id INTEGER NOT NULL, 
	patient_id INTEGER NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	content TEXT NOT NULL, 
	language VARCHAR(10) NOT NULL, 
	input_mode VARCHAR(10) NOT NULL, 
	meta JSON, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(consultation_id) REFERENCES consultations (id) ON DELETE CASCADE, 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);
CREATE INDEX ix_messages_consultation_id ON messages (consultation_id);
CREATE INDEX ix_messages_patient_id ON messages (patient_id);

-- Table: referrals
CREATE TABLE referrals (
	id SERIAL NOT NULL, 
	consultation_id INTEGER NOT NULL, 
	patient_id INTEGER NOT NULL, 
	assessment_id INTEGER, 
	specialty_id INTEGER, 
	urgency VARCHAR(20) NOT NULL, 
	reason TEXT NOT NULL, 
	basis JSON, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(consultation_id) REFERENCES consultations (id) ON DELETE CASCADE, 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(specialty_id) REFERENCES specialties (id) ON DELETE SET NULL
);
CREATE INDEX ix_referrals_consultation_id ON referrals (consultation_id);
CREATE INDEX ix_referrals_patient_id ON referrals (patient_id);

-- Table: symptoms
CREATE TABLE symptoms (
	id SERIAL NOT NULL, 
	consultation_id INTEGER NOT NULL, 
	patient_id INTEGER NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	duration VARCHAR(100), 
	severity VARCHAR(50), 
	onset VARCHAR(100), 
	notes TEXT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(consultation_id) REFERENCES consultations (id) ON DELETE CASCADE, 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);
CREATE INDEX ix_symptoms_consultation_id ON symptoms (consultation_id);
CREATE INDEX ix_symptoms_patient_id ON symptoms (patient_id);

-- Alembic's bookkeeping table: stores the migration version this database is at.
CREATE TABLE alembic_version (
	version_num VARCHAR(32) NOT NULL,
	CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
