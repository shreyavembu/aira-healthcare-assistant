-- Migration 0001: baseline schema (tables created by the original prototype)
-- GENERATED from backend/migrations/versions/0001_baseline.py (Alembic offline mode). Do not edit by hand.
-- Previous version: (empty database)

BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);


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

CREATE TABLE users (
    id SERIAL NOT NULL, 
    email VARCHAR(255) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    full_name VARCHAR(200) NOT NULL, 
    role VARCHAR(20) NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    last_login_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_users_email ON users (email);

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

CREATE TABLE patients (
    id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    date_of_birth DATE, 
    gender VARCHAR(30), 
    phone VARCHAR(40), 
    address VARCHAR(300), 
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
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    UNIQUE (user_id)
);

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
    doctor_note TEXT, 
    reviewed_by_id INTEGER, 
    reviewed_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id), 
    FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
    FOREIGN KEY(reviewed_by_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_consultations_patient_id ON consultations (patient_id);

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

INSERT INTO alembic_version (version_num) VALUES ('0001') RETURNING alembic_version.version_num;

COMMIT;
