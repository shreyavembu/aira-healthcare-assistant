# Security & privacy

AIRA is an **academic prototype**. It implements reasonable prototype-level security and privacy practices. It is **not HIPAA or GDPR compliant and does not claim to be**.

## Implemented

| Area | Implementation | Where |
|---|---|---|
| Authentication | Email and password. Passwords are hashed with **bcrypt** (salted). Stateless **JWT** bearer tokens (HS256, 12-hour expiry) | `app/auth/security.py` |
| Secrets | `AIRA_SECRET_KEY` is generated per install into `backend/.env` (git-ignored). No keys are hard-coded | `start_aira.command`, `app/config.py` |
| Email verification | 6-digit codes, 10-minute expiry, single use, 5 attempts, 60 s resend cooldown, 5 per hour, stored as HMAC-SHA256. Unverified accounts cannot sign in, and old tokens of unverified accounts are refused | `services/otp.py`, `api/auth.py` |
| Separate portals | Patient, doctor and admin sign-in pages; the account type is checked after the password, so it does not reveal which emails exist | `api/auth.py` |
| Authorization (RBAC) | Roles: patient, doctor, admin. Endpoint dependencies are `get_current_patient`, `require_roles(...)` and **`require_clinician` / `ensure_clinical_access`** (admin, or doctor with an **approved** credential application). The user and their status are re-read from the database on every request, so suspensions apply immediately | `app/auth/deps.py` |
| Doctor credential review | Doctors register with registration number, council, qualifications and documents; an admin approves, rejects (with reason), requests information or suspends; every decision is in the verification history and audit log and emailed to the doctor. **Not an official registry check** | `services/doctor_onboarding.py`, `api/admin_doctor_applications.py` |
| Credential documents | PDF/JPG/PNG with content-signature checks, 5 MB, private folder separate from patient reports (`0700`/`0600`, random names, SHA-256 recorded), served only to admins with `no-store`, every view audit-logged | `services/doctor_onboarding.py` |
| Data isolation | Patients can only reach their own records; the patient is resolved from the token, never from request input. Other patients' IDs return 404. Vector-memory searches are always filtered by `patient_id` | `resolve_patient_access`, `rag/store.py` |
| Consent management | Data-processing consent is required at registration. Sharing with doctors is opt-in and can be changed any time, with a timestamp. Doctors only see consenting patients | `models/patient.py`, `api/doctor.py` |
| Audit logging | Logins, failed logins, wrong-portal and unverified sign-ins, verification codes sent and failed, doctor registration, every application view, document view and decision, registration, profile and history changes, consultation start, completion and deletion, report upload, download and deletion, every doctor or admin record view, admin actions | `services/audit.py`, Admin → Audit log |
| Data retention | Configurable retention period for audit logs (`AIRA_AUDIT_RETENTION_DAYS`), applied from Admin | `purge_old_audit_logs` |
| Right to erasure | Patients can delete consultations (including their memory vectors), reports (the file and vectors) and history entries | API `DELETE` endpoints |
| Data minimisation / locality | The LLM, embeddings and speech recognition all run **locally**, so no health data goes to a third-party AI service | Ollama, faster-whisper |
| Input validation | Pydantic schemas with length and range limits. Upload type allowlist and size limit. Safe static-file serving | `schemas/`, `api/reports.py`, `main.py` |
| Safe AI output | Deterministic red-flag rules, risk escalation only, softened diagnostic language, no prescription-drug starts, a disclaimer on every screen | `app/safety/` |

## Required for real clinical deployment (not implemented)

- **Transport encryption:** TLS everywhere (for example a reverse proxy with certificates), HSTS, and secure cookies instead of `localStorage` tokens.
- **Encryption at rest:** encrypted PostgreSQL storage or column-level encryption for health data, encrypted object storage (S3 SSE or MinIO KMS), and encrypted backups.
- **End-to-end encryption and key management:** a KMS or HSM, key rotation, and per-tenant keys.
- **Identity:** MFA, password policy and lockout, rate limiting on login and on the public registration endpoints, refresh tokens and token revocation, SSO for clinicians.
- **Credential verification:** integration with the official register (for example the NMC's Indian Medical Register or state council registers), periodic re-verification, and antivirus scanning of uploaded documents.
- **Stronger authorization:** clinician–patient care relationships instead of blanket consent, break-glass access with review, and fine-grained consent (per purpose and per data type).
- **Audit:** tamper-evident (append-only or WORM) audit storage, centralised logging and SIEM, and access reviews.
- **Regulatory:** a HIPAA risk analysis, BAAs with any vendors, GDPR lawful basis, DPIA, data-subject request workflows, records of processing, and breach-notification procedures.
- **Clinical safety:** a clinical safety case (for example DCB0129/0160 in the UK), validation of the triage rules and model outputs by clinicians, monitoring and incident reporting, and possible regulation as a medical device (SaMD).
- **Operations:** vulnerability scanning, dependency pinning and SBOM, backups and disaster recovery, and least-privilege database roles.
