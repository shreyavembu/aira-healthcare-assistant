# AIRA database

AIRA stores its data in **PostgreSQL** (database name `aira`). The tables are defined in Python with
**SQLAlchemy** models, and every change to the table structure is made by a versioned **Alembic migration**.
This folder contains the same information as plain SQL, so you can read it without knowing Python.

```
database/
├── schema.sql                     the complete current schema (all tables, keys and indexes)  — generated
├── migrations/                    one SQL file per schema version, oldest first                — generated
│   ├── 0001_baseline.sql          the 12 original tables
│   ├── 0002_conversation_continuity.sql   consultations.reopened_at
│   ├── 0003_doctor_directory.sql  specialties, doctors, referrals, patients.city (+ 15 specialties)
│   ├── 0004_consent_records.sql   consent history table (+ back-fill for existing patients)
│   ├── 0005_email_verification.sql  users.email_verified_at, email_otps (only listed demo accounts pre-verified)
│   ├── 0006_doctor_applications.sql doctor_applications, doctor_documents, doctor_application_events
│   └── 0007_appointments.sql      appointment_slots, appointments (booking, doctor notes, follow-up)
├── seed.sql                       OPTIONAL demo data: 14 fictional doctors, labelled 'demo'
└── examples/
    ├── create_patient_account.sql what happens in the database when a patient registers
    ├── create_doctor_account.sql  what happens when an admin creates a doctor account
    └── useful_queries.sql         read-only queries for demonstrations
```

## 1. Where are the tables defined?

| Layer | File(s) | Role |
|---|---|---|
| **Source of truth** | `backend/app/models/*.py` | SQLAlchemy classes, e.g. `class Patient(Base): __tablename__ = "patients"` |
| **Versioned changes** | `backend/migrations/versions/000N_*.py` | Alembic migrations: Python scripts that create or alter tables |
| **Readable SQL** | `database/schema.sql`, `database/migrations/*.sql` | Generated from the two layers above by `backend/scripts/export_sql.py` |

**Does AIRA use SQLAlchemy-generated tables or SQL migrations? Both, in a controlled way.**

- The *models* describe the tables in Python.
- The *Alembic migrations* are the only way the real database is created or changed. On startup, `init_db()` in `backend/app/database.py` runs `alembic upgrade head`.
- The *SQL files* here are generated from these, so there is **one schema, not two**.
- Three automated tests guarantee they stay consistent (`backend/tests/test_sql_files.py`):
  1. `schema.sql` must equal what the models produce;
  2. the migration SQL files must equal what Alembic produces;
  3. `alembic check`: applying every migration must give exactly the schema the models describe.

## 2. The tables (20 + Alembic's version table)

| Area | Tables |
|---|---|
| Accounts & consent | `users` (login, role, bcrypt password hash, `email_verified_at`), `email_otps` (hashed 6-digit email codes), `patients` (profile, one per patient user), `consent_records` (history of consent decisions) |
| Doctor onboarding | `doctor_applications` (credential review status, one per doctor user), `doctor_documents` (private credential files), `doctor_application_events` (verification history) |
| Medical history | `medical_conditions`, `allergies`, `medications` (each has `source`: patient / conversation / doctor / report) |
| Consultations | `consultations`, `messages`, `symptoms`, `assessments`, `referrals` (doctor recommendations) |
| Doctor directory | `specialties` (reference list), `doctors` (verified / unverified / demo listings) |
| Other | `medical_reports`, `audit_logs`, `knowledge_documents` |
| Bookkeeping | `alembic_version`: which migration the database is at |

Key relationships (foreign keys):

```
users 1──1 patients 1──* consultations 1──* messages
                    │                  ├──* symptoms
                    │                  ├──* assessments
                    │                  └──* referrals *──1 specialties
                    ├──* medical_conditions / allergies / medications / medical_reports
                    └──* consent_records
specialties 1──* doctors *──0..1 users   (a directory entry may be linked to a doctor's login account)
users 1──* email_otps
users 1──0..1 doctor_applications 1──* doctor_documents
                                  └──* doctor_application_events
```

Deleting a patient deletes their dependent records (`ON DELETE CASCADE`). Audit logs keep the entry and only lose the user link (`ON DELETE SET NULL`).

## 3. How is a new account inserted?

**Automatically, by the backend, in one transaction.** The registration form calls `POST /api/auth/register`, which calls `create_patient_account()` in `backend/app/services/accounts.py`. These statements are executed (captured from the PostgreSQL log; see `examples/create_patient_account.sql`):

```
BEGIN
  SELECT id FROM users WHERE lower(email) = …                  -- email must be unique
  INSERT INTO users (email, password_hash, role='patient', …)  RETURNING id
  INSERT INTO patients (user_id = <that id>, consent…, …)      RETURNING id
  INSERT INTO consent_records (patient_id, 'data_processing', true, 'registration'), (…, 'share_with_doctors', …)
COMMIT          -- or ROLLBACK if anything fails: no half-created accounts
```

- **Passwords** are never stored: `password_hash` holds a salted **bcrypt** hash (`$2b$12$…`), made by `hash_password()` in `backend/app/auth/security.py`.
- **Doctors** register through "AIRA for doctors" (`POST /api/auth/register/doctor`, `create_doctor_account()` in `backend/app/services/doctor_onboarding.py`). One transaction inserts `users` (role `doctor`), `doctor_applications` (status `pending`), one `doctor_documents` row per file, a `doctors` directory row (status `unverified`, hidden from patients) and the first `doctor_application_events` row; the files are written to private storage and deleted again if the transaction fails. An admin can also create a doctor (`POST /api/admin/users`): `users` + `doctors` (unverified) + `doctor_applications` (pending).
- **Every new account** starts with `email_verified_at = NULL` and gets an `email_otps` row; the email is confirmed with the 6-digit code.
- **Admins** are created the same way (`users` row only).
- **Admins cannot create patient accounts**, because a patient's consent must come from the patient.
- **Tests:** `backend/tests/test_accounts.py`. One test forces a failure *after* the INSERTs and checks that no user, patient or consent row remains.

## 4. How is the database updated when the application changes?

1. Change a model in `backend/app/models/`, for example add a column.
2. Create a migration:
   ```bash
   cd backend && .venv/bin/alembic revision --autogenerate -m "describe the change"
   ```
   Alembic compares the models with the database and writes `backend/migrations/versions/<id>_….py`. Review it, and add data back-fills if needed (see `0004`).
3. Apply it with `.venv/bin/alembic upgrade head`. This also happens automatically when AIRA starts.
4. Regenerate the readable SQL:
   ```bash
   .venv/bin/python -m scripts.export_sql
   ```
5. Run the tests (`.venv/bin/python -m pytest`). The SQL-consistency tests fail if step 4 was forgotten.

**Existing data is never dropped.** A migration only adds or alters what changed, and the database records its version in `alembic_version`.

AIRA's original database, created before migrations existed, was **stamped** as version `0001` after a check that its schema was identical to the baseline migration. Only `0002`–`0004` were then applied. Every user, consultation and message was kept, and the row counts were checked before and after. A full backup was taken first with `pg_dump` (`backups/`, git-ignored because it contains personal data).

Useful commands:

```bash
cd backend
.venv/bin/alembic current          # version of the connected database
.venv/bin/alembic history          # list of migrations
.venv/bin/alembic downgrade -1     # undo the latest migration (each has a downgrade())
psql aira -f ../database/examples/useful_queries.sql
```

## 5. Initialising a new database

- **Normal way:** start AIRA. `init_db()` creates every table by running all migrations, then `scripts/seed_demo.py` adds demo data.
- **Manual way, plain SQL only:**
  ```bash
  createdb aira_new
  for f in database/migrations/*.sql; do psql aira_new -f "$f"; done
  psql aira_new -f database/seed.sql        # optional fictional demo directory
  ```

## 6. Demo data is separated from real data

- Demo *login* accounts all use the domain `@aira.demo`. They are created by `backend/scripts/seed_demo.py`.
- Demo *doctor directory* entries have `verification_status = 'demo'` and "(fictional)" in their name and hospital. They have no phone numbers, emails or registration numbers, and the app labels them "DEMO — fictional, not a real doctor".
- To remove the demo directory entries: `DELETE FROM doctors WHERE verification_status = 'demo';`
- Real doctors are added by an admin and only shown as verified after **Verify**. Verification requires a medical registration number and a written source, such as a State or National Medical Council register check. Who verified the entry and when is stored too.
