-- Read-only queries for demonstrating the database during a viva:   psql aira -f database/examples/useful_queries.sql
-- (None of these print password hashes.)

-- Which migration version is this database at?
SELECT version_num AS schema_version FROM alembic_version;

-- How many rows are in each main table?
SELECT 'users' AS table_name, count(*) FROM users UNION ALL
SELECT 'patients', count(*) FROM patients UNION ALL
SELECT 'consultations', count(*) FROM consultations UNION ALL
SELECT 'messages', count(*) FROM messages UNION ALL
SELECT 'doctors (directory)', count(*) FROM doctors UNION ALL
SELECT 'referrals', count(*) FROM referrals;

-- Accounts by role (one users row per login; patients also have a patients row)
SELECT u.role, count(*) AS accounts, count(p.id) AS with_patient_profile
FROM users u LEFT JOIN patients p ON p.user_id = u.id GROUP BY u.role;

-- A patient's consultations with message counts and risk level (foreign keys in action)
SELECT c.id, c.started_at::date, c.title, c.status, c.risk_level, count(m.id) AS messages
FROM consultations c LEFT JOIN messages m ON m.consultation_id = c.id
GROUP BY c.id ORDER BY c.started_at DESC LIMIT 10;

-- Doctor recommendations with the suggested specialty
SELECT r.consultation_id, r.urgency, s.name AS suggested_specialty, r.created_at::date
FROM referrals r LEFT JOIN specialties s ON s.id = r.specialty_id ORDER BY r.id DESC LIMIT 10;

-- Directory entries by verification status (only 'verified' and clearly labelled 'demo' rows are shown to patients)
SELECT verification_status, count(*) FROM doctors WHERE is_active GROUP BY verification_status;

-- Consent history
SELECT patient_id, consent_type, granted, recorded_via, recorded_at::date FROM consent_records ORDER BY id DESC LIMIT 10;
