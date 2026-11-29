-- =====================================================================
-- HOW A NEW PATIENT ACCOUNT IS INSERTED  (educational example)
-- ---------------------------------------------------------------------
-- In the application this happens automatically when someone submits the Register form:
--   frontend Register.tsx -> POST /api/auth/register (backend/app/api/auth.py: register)
--   -> backend/app/services/accounts.py: create_patient_account()
--
-- The statements below are the SAME statements SQLAlchemy sends to PostgreSQL
-- (captured from the database log), written out by hand so they can be read in a viva.
--
-- IMPORTANT: the password is never stored. The application stores a bcrypt hash
-- (backend/app/auth/security.py: hash_password). Replace the placeholder below with a
-- real hash only if you run this file manually on a TEST database.
-- =====================================================================

BEGIN;   -- start ONE transaction: either every row below is saved, or none is

-- 1) The email must be unique (the app checks first, and users.email also has a UNIQUE index)
SELECT id FROM users WHERE lower(email) = lower('new.patient@example.com');

-- 2) Login account. RETURNING id gives the new user's primary key to the next statement.
WITH new_user AS (
    INSERT INTO users (email, password_hash, full_name, role, is_active, created_at)
    VALUES ('new.patient@example.com',
            '$2b$12$REPLACE_WITH_A_BCRYPT_HASH_GENERATED_BY_THE_APP................',
            'New Patient', 'patient', TRUE, CURRENT_TIMESTAMP)
    RETURNING id
),
-- 3) Patient profile, linked to the user by a FOREIGN KEY (patients.user_id -> users.id)
new_patient AS (
    INSERT INTO patients (user_id, preferred_language, consent_data_processing, consent_share_with_doctors,
                          consent_updated_at, created_at, updated_at)
    SELECT id, 'en', TRUE, FALSE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP FROM new_user
    RETURNING id
)
-- 4) Consent history: one row per consent decision (consent_records.patient_id -> patients.id)
INSERT INTO consent_records (patient_id, consent_type, granted, recorded_via, recorded_at)
SELECT id, 'data_processing', TRUE, 'registration', CURRENT_TIMESTAMP FROM new_patient
UNION ALL
SELECT id, 'share_with_doctors', FALSE, 'registration', CURRENT_TIMESTAMP FROM new_patient;

COMMIT;  -- make all rows permanent together.  On any error the app runs ROLLBACK instead,
         -- so a half-created account (a user without a patient profile) can never exist.

-- Check the result:
-- SELECT u.id, u.email, u.role, p.id AS patient_id, c.consent_type, c.granted
-- FROM users u JOIN patients p ON p.user_id = u.id JOIN consent_records c ON c.patient_id = p.id
-- WHERE u.email = 'new.patient@example.com';
