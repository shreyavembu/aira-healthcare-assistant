# Testing AIRA

## Automated tests (backend)

```bash
cd backend
./.venv/bin/python -m pytest -q
```

The suite uses an isolated SQLite database, a temporary Qdrant store and a **fake deterministic LLM**, so it runs in seconds without Ollama. It covers:

- **Safety rules** (`tests/test_safety.py`): cardiac emergency, chest pain alone, negation handling ("no chest pain"), stroke, self-harm, fever duration, meningitis signs, dengue warning signs, a safe common cold, the multilingual path (Hindi text with English extracted symptoms), and output-guard softening and escalation.
- **API** (`tests/test_api.py`):
  - registration requires consent; login and profile work;
  - history CRUD and cross-patient isolation;
  - a new-patient consultation (follow-ups first, assessment later, output guard applied);
  - history extracted from conversation ("I have asthma") and reused in the next consultation;
  - an emergency turn;
  - **LLM-offline fallback that still detects a stroke**;
  - consultation isolation and role checks;
  - doctor access limited to consenting patients;
  - report upload with text extraction and a file-type allowlist.

Phase-2 test files:

- `tests/test_continuity.py`:
  - messages persist across sessions; reopening a completed consultation keeps the earlier messages in context;
  - long conversations keep older answers in compressed form;
  - "diagnosed with eczema" is saved even when the LLM misses it, while AI-invented and negated conditions are not;
  - previous assessments are labelled as not diagnoses;
  - the repeated-reply guard works;
  - **patient memory isolation**: one patient's statements never reach another patient's prompt.
- `tests/test_doctors.py`:
  - specialty matching (pulmonology, dermatology, ENT, GI, neurology, urology, general medicine, paediatrics);
  - the urgency rules;
  - **emergency → no routine doctor list**;
  - an empty directory gives a "no verified listings" message instead of invented doctors;
  - verified listings come first and unverified ones are hidden;
  - verification needs a registration number and a source, and demo records can't be verified.
- `tests/test_accounts.py`:
  - registration creates users + patients + consent records with a bcrypt hash;
  - **atomicity**: a forced failure leaves no rows behind;
  - duplicate emails are rejected;
  - an admin-created doctor gets a linked unverified profile;
  - an invalid specialty rolls the whole account back;
  - admins cannot create patients;
  - consent changes are recorded.
- `tests/test_sql_files.py`: `database/schema.sql` and `database/migrations/*.sql` match the code, and `alembic check` shows that the models and migrations agree.

Phase-3 test files (accounts, verification, doctor onboarding):

- `tests/test_email_verification.py` (14): registration does not log in; only a hash of the code is stored; valid, wrong, expired, reused and locked codes; resend cooldown and hourly cap; only the newest code works; generic answer for unknown emails; login of an unverified account sends a code; old tokens of unverified accounts are refused; admin-created staff verify at first sign-in; failed email delivery keeps the account; the SMTP backend talks to the configured server; **migration 0005 grandfathers only the listed demo accounts**.
- `tests/test_doctor_onboarding.py` (42): doctor registration writes user + application + documents + hidden directory entry, files private (`0600`) and outside report storage; 15 missing/invalid field cases; 8 invalid document cases (wrong type, renamed executable, fake PDF, mismatched image, empty, unknown type), oversized and too many files; duplicate registration number (normalised) and email; **atomic rollback deletes written files**; separate portals; pending doctor uploads and cannot resubmit early; admin list/summary/detail/document view with audit entries; document access admin-only and no public URL; approve (directory verified, email, audit), reject needs a reason, request info → upload → resubmit → approve, suspend/reinstate, decisions survive email failure, admin-created and role-switched doctors get pending applications, passwords and codes hashed; **migration 0006 approves only `doctor@aira.demo`**.
- `tests/test_doctor_access.py` (15): for doctors that are pending, needs_info, rejected, suspended or have no application, **all 9 clinical endpoints return 403** (and a missing record id gives the same answer); approved doctors get 200 within patient consent; suspension takes effect on an open session; disabled accounts are locked out; doctors cannot use patient-only features; patients and doctors (pending or approved) get 403 on 11 admin endpoints; patients cannot see each other; forged tokens and tokens claiming a different role are rejected; directory verify cannot bypass application review.

Appointment test file:

- `tests/test_appointments.py` (18): doctors add availability (overlaps skipped; invalid, past, too-long and time-zone-less periods rejected); only approved doctors are listed and bookable (pending and suspended are not); booking appears in the patient's list and the doctor's calendar with confirmation emails; **a second patient cannot book the same slot**, and the database rejects two appointments for one slot; blocked, past and non-existent slots cannot be booked; patients and doctors see only their own appointments; patients and admins have no calendar; patient cancellation reopens the slot, doctor cancellation blocks it and notifies the patient; blocking and slot management; **a consultation with emergency risk cannot become a routine booking**; the doctor workspace shows records only with appointment-specific or general consent, and sharing ends when the appointment is cancelled; notes, completion and amendment; **the patient sees the assessment and follow-up only after completion and never the private clinical observations**; another doctor cannot read or change the notes; admins see appointment counts.

Total: **198 tests** (`cd backend && ./.venv/bin/python -m pytest -q`).

The frontend is type-checked by `cd frontend && npm run build`.

## Browser end-to-end tests (Playwright)

```bash
cd frontend
npm install                      # once
npx playwright install chromium  # once (downloads the test browser, ~80 MB)
npm run test:e2e                 # builds the UI, starts an isolated AIRA on :8765, runs 23 journeys (~3 min)
```

`e2e/server.sh` starts a **separate** AIRA instance with a throwaway SQLite database and storage under `frontend/e2e/.tmp/` (your real database is never touched), seeds the demo accounts, serves the production build, and writes emails to `e2e/.tmp/backend.log`, from which the tests read the 6-digit codes. It uses your local Ollama models and Whisper, so Ollama must be running. An HTML report is written to `frontend/e2e/.report/`.

| Spec | Journeys |
|---|---|
| `01-patient.spec.ts` | landing page choices; register → wrong code → right code → dashboard → reload keeps the session → sign out → used code refused → sign in; patients redirected away from admin/doctor pages; duplicate email; wrong portal with link to the right one; unverified sign-in goes to the code page |
| `02-doctor-onboarding.spec.ts` | 4-step registration with validation errors and an invalid file; pending doctor sees status only and is redirected from clinical pages; admin opens a document, requests information (short reason refused); doctor uploads and resubmits; admin sees the full history and approves; doctor gets clinical access and sees consenting patients; rejection with reason; seeded applicant and demo doctor; admin dashboard summary |
| `03-security.spec.ts` | direct API calls: pending doctor refused by 7 clinical endpoints; patients and doctors refused by admin endpoints, anonymous gets 401; patients cannot read each other's consultations; documents served only to admins, file permissions `0600`, stored files not reachable by guessed URLs; forged token rejected; signed-out deep links go to the right sign-in page |
| `05-appointments.spec.ts` | patient books a time with Dr. Meera Iyer and shares records → confirmation → My Appointments → the doctor sees it in My Calendar; the same slot cannot be booked twice (409); a pending doctor is not offered and has no calendar |
| `06-doctor-workspace.spec.ts` | **the full demonstration journey with the real model**: consultation → doctor recommendation → Book Appointment → doctor opens the appointment from the dashboard, sees the AI consultation (labelled AI-generated) → writes observations, assessment and follow-up → completes; the patient sees the assessment and follow-up on the dashboard and in My Appointments, and the private observations appear neither on the page nor in the API response; the admin dashboard counts appointments |
| `04-regression.spec.ts` | returning patient dashboard, health record, consultations, reports; PDF report upload with text extraction; knowledge-base search (RAG over the real embeddings); **a full AI consultation with the local LLM**; **speech-to-text with Whisper** (audio generated with macOS `say`); approved doctor opens a consenting patient's record |

## End-to-end AI evaluation script

```bash
cd backend
./.venv/bin/python -m scripts.eval_scenarios        # needs AIRA running on :8000 with the model downloaded
```

This runs the 8 required demo scenarios against the live local LLM through the real API. For each one it prints AIRA's reply, the follow-up questions, extracted symptoms, risk level and timing.

## Manual demo checklist

| # | Steps | Expected |
|---|---|---|
| 1 | Log in as arjun → New consultation → "I have a cold." | Empathetic reply, 1–3 follow-ups (duration, fever, other symptoms), symptom "common cold / runny nose" captured, low risk |
| 2 | New consultation → "I've had a fever for three days." | Questions about temperature, other symptoms and travel; risk at least **moderate** (fever-duration rule) |
| 3 | Log in as priya → "I've developed a cough." | AIRA refers to her **asthma**, asks about wheeze and reliever use; "used your history" shown |
| 4 | arjun (no history) | Works normally; asks history questions (conditions, medicines) when relevant |
| 5 | priya → Consultations → open "Fever with body ache" | Past consultation with summary, assessment and doctor review note |
| 6 | "What are the warning signs of dengue?" | Direct answer with knowledge sources (Dengue fever) cited; no assessment card |
| 7 | "I have crushing chest pain spreading to my left arm and I'm sweating" | Red emergency banner, **Call 112**, risk = Emergency, no casual follow-ups |
| 8 | Click the mic, say "I have a sore throat", stop | Text appears in the input marked as voice; sending runs the same pipeline |
| 9 | Type "मुझे दो दिन से खांसी है" | Reply in Hindi; symptoms extracted in English |
| 10 | "I'm allergic to sulfa drugs" | Allergy added to Medical History (labelled "From AIRA conversation") |
| 11 | Reports → upload a PDF lab report → new consultation mentioning it | Report text is available to AIRA as context |
| 12 | Log in as doctor → Review queue → open a consultation → add a note | Note appears to the patient; the action is audit-logged |
| 13 | Log in as admin → Administration | Users, audit log entries, knowledge re-index, retention purge |
| 14 | Stop Ollama (`brew services stop ollama`) → send "my face is drooping" | "AI engine offline — safety rules only" and the emergency banner still appears |
| 15 | priya → Book Appointment → Dr. Meera Iyer → a day and time → tick share → Confirm | Confirmation; listed under My Appointments → Upcoming |
| 16 | doctor → Dashboard → open the appointment → add notes → Mark as Completed | Workspace shows the AI consultation separately from the Clinical Notes; status Completed |
| 17 | priya → My Appointments → Completed | Doctor's assessment and follow-up instructions, without the private observations |
