-- Migration 0003: doctor directory, specialties, referrals, patients.city
-- GENERATED from backend/migrations/versions/0003_doctor_directory.py (Alembic offline mode). Do not edit by hand.
-- Previous version: 0002

BEGIN;


CREATE TABLE specialties (
    id SERIAL NOT NULL, 
    code VARCHAR(50) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    description TEXT, 
    PRIMARY KEY (id), 
    UNIQUE (code)
);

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
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
    FOREIGN KEY(verified_by_id) REFERENCES users (id) ON DELETE SET NULL, 
    UNIQUE (user_id)
);

CREATE INDEX ix_doctors_city ON doctors (city);

CREATE INDEX ix_doctors_specialty_id ON doctors (specialty_id);

CREATE INDEX ix_doctors_verification_status ON doctors (verification_status);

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

ALTER TABLE patients ADD COLUMN city VARCHAR(100);

INSERT INTO specialties (code, name, description) VALUES ('general_medicine', 'General Medicine / Family Physician', 'First point of contact for most new or general symptoms (fever, cold, fatigue).');

INSERT INTO specialties (code, name, description) VALUES ('pulmonology', 'Pulmonology (Chest & Lungs)', 'Asthma, COPD, persistent cough, breathlessness, chest infections.');

INSERT INTO specialties (code, name, description) VALUES ('cardiology', 'Cardiology (Heart)', 'Chest pain, palpitations, high blood pressure, heart disease.');

INSERT INTO specialties (code, name, description) VALUES ('dermatology', 'Dermatology (Skin)', 'Rashes, eczema, psoriasis, acne, itching, skin infections.');

INSERT INTO specialties (code, name, description) VALUES ('ent', 'ENT (Ear, Nose & Throat)', 'Sore throat, sinus problems, ear pain, hearing problems, tonsillitis.');

INSERT INTO specialties (code, name, description) VALUES ('gastroenterology', 'Gastroenterology (Digestive system)', 'Abdominal pain, acid reflux, diarrhoea, vomiting, liver problems.');

INSERT INTO specialties (code, name, description) VALUES ('neurology', 'Neurology (Brain & Nerves)', 'Headache, migraine, dizziness, numbness, seizures.');

INSERT INTO specialties (code, name, description) VALUES ('endocrinology', 'Endocrinology (Diabetes & Hormones)', 'Diabetes, thyroid disorders, hormonal problems.');

INSERT INTO specialties (code, name, description) VALUES ('urology_nephrology', 'Urology / Nephrology (Urinary tract & Kidneys)', 'Urinary symptoms, kidney problems, stones.');

INSERT INTO specialties (code, name, description) VALUES ('obstetrics_gynaecology', 'Obstetrics & Gynaecology', 'Pregnancy, menstrual problems, PCOS, gynaecological symptoms.');

INSERT INTO specialties (code, name, description) VALUES ('paediatrics', 'Paediatrics (Children)', 'Health problems in infants and children.');

INSERT INTO specialties (code, name, description) VALUES ('orthopaedics', 'Orthopaedics (Bones & Joints)', 'Back pain, joint pain, injuries, arthritis.');

INSERT INTO specialties (code, name, description) VALUES ('psychiatry', 'Psychiatry / Mental Health', 'Anxiety, depression, sleep problems, emotional distress.');

INSERT INTO specialties (code, name, description) VALUES ('ophthalmology', 'Ophthalmology (Eyes)', 'Eye pain, red eye, vision problems.');

INSERT INTO specialties (code, name, description) VALUES ('emergency_medicine', 'Emergency Medicine', 'Life-threatening or time-critical conditions (emergency department).');

UPDATE alembic_version SET version_num='0003' WHERE alembic_version.version_num = '0002';

COMMIT;
