-- Migration 0004: consent records
-- GENERATED from backend/migrations/versions/0004_consent_records.py (Alembic offline mode). Do not edit by hand.
-- Previous version: 0003

BEGIN;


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

INSERT INTO consent_records (patient_id, consent_type, granted, recorded_via, recorded_at)
        SELECT id, 'data_processing', consent_data_processing, 'migration_backfill', COALESCE(consent_updated_at, created_at) FROM patients;

INSERT INTO consent_records (patient_id, consent_type, granted, recorded_via, recorded_at)
        SELECT id, 'share_with_doctors', consent_share_with_doctors, 'migration_backfill', COALESCE(consent_updated_at, created_at) FROM patients;

UPDATE alembic_version SET version_num='0004' WHERE alembic_version.version_num = '0003';

COMMIT;
