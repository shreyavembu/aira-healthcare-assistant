-- =====================================================================
-- AIRA OPTIONAL DEMO DATA  (database/seed.sql)
-- ---------------------------------------------------------------------
-- * Everything in this file is FICTIONAL and labelled verification_status = 'demo'.
-- * The app shows demo listings with a "DEMO — fictional" badge and never marks them verified
--   (the /verify endpoint refuses demo records).
-- * No phone numbers, emails or registration numbers are included: nobody can be contacted by mistake.
-- * Real (verified) doctors are added by an admin in the app (Administration > Doctor directory)
--   and verified against a stated source, e.g. the National/State Medical Council register.
-- * Safe to run more than once (each INSERT checks NOT EXISTS first).
-- * Demo PATIENT/DOCTOR/ADMIN LOGIN accounts are created by backend/scripts/seed_demo.py,
--   because passwords must be bcrypt-hashed by the application (see examples/create_patient_account.sql).
--
-- Run manually:   psql aira -f database/seed.sql
-- Remove all demo directory rows:   DELETE FROM doctors WHERE verification_status = 'demo';
-- =====================================================================

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo General Physician (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'general_medicine' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo General Physician (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Pulmonologist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'pulmonology' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Pulmonologist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Cardiologist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'cardiology' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Cardiologist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Dermatologist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'dermatology' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Dermatologist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo ENT Specialist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'ent' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo ENT Specialist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Gastroenterologist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'gastroenterology' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Gastroenterologist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Neurologist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'neurology' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Neurologist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Endocrinologist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'endocrinology' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Endocrinologist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Urologist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'urology_nephrology' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Urologist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Gynaecologist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'obstetrics_gynaecology' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Gynaecologist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Paediatrician (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'paediatrics' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Paediatrician (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Orthopaedic Surgeon (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'orthopaedics' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Orthopaedic Surgeon (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Psychiatrist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'psychiatry' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Psychiatrist (fictional)');

INSERT INTO doctors (full_name, specialty_id, qualifications, hospital, city, state, consultation_info, languages,
                     verification_status, is_active, created_at, updated_at)
SELECT 'Dr. Demo Ophthalmologist (fictional)', s.id, 'DEMO — no real qualifications', 'AIRA Demo Hospital (fictional)', 'Chennai', 'Tamil Nadu',
       'DEMO RECORD — not a real doctor. For testing the recommendation feature only.', 'English, Tamil',
       'demo', TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM specialties s
WHERE s.code = 'ophthalmology' AND NOT EXISTS (SELECT 1 FROM doctors d WHERE d.full_name = 'Dr. Demo Ophthalmologist (fictional)');
