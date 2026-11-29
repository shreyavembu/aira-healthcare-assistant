-- Migration 0005: email verification: users.email_verified_at and email_otps
-- GENERATED from backend/migrations/versions/0005_email_verification.py (Alembic offline mode). Do not edit by hand.
-- Previous version: 0004

BEGIN;


ALTER TABLE users ADD COLUMN email_verified_at TIMESTAMP WITH TIME ZONE;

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

UPDATE users SET email_verified_at=users.created_at WHERE lower(users.email) IN ('admin@aira.demo', 'doctor@aira.demo', 'priya@aira.demo', 'arjun@aira.demo', 'rahul@aira.demo', 'ananya@aira.demo');

UPDATE alembic_version SET version_num='0005' WHERE alembic_version.version_num = '0004';

COMMIT;
