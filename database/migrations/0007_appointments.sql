-- Migration 0007: appointments: doctor availability slots and patient bookings
-- GENERATED from backend/migrations/versions/0007_appointments.py (Alembic offline mode). Do not edit by hand.
-- Previous version: 0006

BEGIN;


CREATE TABLE appointment_slots (
    id SERIAL NOT NULL, 
    doctor_id INTEGER NOT NULL, 
    starts_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    ends_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(doctor_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_slot_doctor_start UNIQUE (doctor_id, starts_at)
);

CREATE INDEX ix_appointment_slots_doctor_id ON appointment_slots (doctor_id);

CREATE INDEX ix_appointment_slots_starts_at ON appointment_slots (starts_at);

CREATE INDEX ix_appointment_slots_status ON appointment_slots (status);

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
    FOREIGN KEY(consultation_id) REFERENCES consultations (id) ON DELETE SET NULL, 
    FOREIGN KEY(doctor_id) REFERENCES users (id) ON DELETE CASCADE, 
    FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
    FOREIGN KEY(slot_id) REFERENCES appointment_slots (id) ON DELETE SET NULL, 
    UNIQUE (slot_id)
);

CREATE INDEX ix_appointments_doctor_id ON appointments (doctor_id);

CREATE INDEX ix_appointments_patient_id ON appointments (patient_id);

CREATE INDEX ix_appointments_starts_at ON appointments (starts_at);

CREATE INDEX ix_appointments_status ON appointments (status);

UPDATE alembic_version SET version_num='0007' WHERE alembic_version.version_num = '0006';

COMMIT;
