-- =====================================================================
-- HOW AN ADMIN-CREATED DOCTOR ACCOUNT IS INSERTED  (educational example)
-- ---------------------------------------------------------------------
-- App path: Administration page -> POST /api/admin/users {role: "doctor", specialty_code, ...}
--   -> backend/app/services/accounts.py: create_staff_account()
-- Doctors cannot self-register: an admin creates the account, and the linked directory profile
-- starts as 'unverified' until an admin verifies it against a stated source (POST /api/admin/doctors/{id}/verify).
-- =====================================================================

BEGIN;

WITH new_user AS (
    INSERT INTO users (email, password_hash, full_name, role, is_active, created_at)
    VALUES ('dr.example@example.com', '$2b$12$REPLACE_WITH_A_BCRYPT_HASH_GENERATED_BY_THE_APP................',
            'Dr. Example', 'doctor', TRUE, CURRENT_TIMESTAMP)
    RETURNING id
)
-- Directory profile linked to the login account (doctors.user_id -> users.id, UNIQUE)
INSERT INTO doctors (full_name, specialty_id, registration_number, city, verification_status, user_id, is_active, created_at, updated_at)
SELECT 'Dr. Example', s.id, 'REG-NUMBER-TO-BE-CHECKED', 'Chennai', 'unverified', new_user.id, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
FROM new_user, specialties s
WHERE s.code = 'dermatology';

COMMIT;

-- Verification (what the admin "Verify" button does):
-- UPDATE doctors SET verification_status = 'verified',
--        verification_source = 'State Medical Council register, reg. no. checked on 2026-11-02',
--        verified_at = CURRENT_TIMESTAMP, verified_by_id = <admin user id>
-- WHERE id = <doctor id> AND registration_number IS NOT NULL AND verification_status <> 'demo';
