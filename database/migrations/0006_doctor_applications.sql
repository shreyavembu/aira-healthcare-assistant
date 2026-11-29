-- Migration 0006: doctor applications: credential review, documents and verification history
-- GENERATED from backend/migrations/versions/0006_doctor_applications.py (Alembic offline mode). Do not edit by hand.
-- Previous version: 0005

BEGIN;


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
    FOREIGN KEY(decided_by_id) REFERENCES users (id) ON DELETE SET NULL, 
    FOREIGN KEY(specialty_id) REFERENCES specialties (id) ON DELETE SET NULL, 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_doctor_app_council_regno UNIQUE (medical_council, registration_number), 
    UNIQUE (user_id)
);

CREATE INDEX ix_doctor_applications_status ON doctor_applications (status);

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
    FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, 
    FOREIGN KEY(application_id) REFERENCES doctor_applications (id) ON DELETE CASCADE
);

CREATE INDEX ix_doctor_application_events_application_id ON doctor_application_events (application_id);

INSERT INTO doctor_applications (user_id, status, phone, registration_number, qualifications, specialty_id,
                                         hospital, city, source, status_reason, submitted_at, updated_at, decided_at)
        SELECT u.id,
               CASE WHEN lower(u.email) IN ('doctor@aira.demo') THEN 'approved' ELSE 'pending' END,
               d.phone, d.registration_number, d.qualifications, d.specialty_id, d.hospital, d.city,
               'migration', NULL, u.created_at, u.created_at,
               CASE WHEN lower(u.email) IN ('doctor@aira.demo') THEN u.created_at ELSE NULL END
        FROM users u LEFT JOIN doctors d ON d.user_id = u.id
        WHERE u.role = 'doctor';

INSERT INTO doctor_application_events (application_id, actor_id, action, from_status, to_status, note, created_at)
        SELECT a.id, NULL, CASE WHEN a.status = 'approved' THEN 'approved' ELSE 'submitted' END, NULL, a.status,
               CASE WHEN a.status = 'approved' THEN 'Trusted seeded demo account, approved by migration 0006 (not a real clinician).' ELSE 'Existing doctor account from before credential review was introduced (migration 0006); awaiting admin review.' END, a.submitted_at
        FROM doctor_applications a;

UPDATE alembic_version SET version_num='0006' WHERE alembic_version.version_num = '0005';

COMMIT;
