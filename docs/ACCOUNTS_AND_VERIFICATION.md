# Accounts, email verification and doctor credential review

AIRA has separate patient and doctor journeys, similar in structure to doctor platforms such as Practo, while remaining an AI health assistant. AIRA does **not** provide appointment booking.

## The three journeys

| | Patient | Doctor ("AIRA for doctors") | Administrator |
|---|---|---|---|
| Sign up | `/register` | `/for-doctors/register` (4 steps) | created by another admin |
| Sign in | `/login` | `/for-doctors/login` | `/admin/login` |
| Landing page | `/welcome` offers both journeys | | link at the bottom of `/welcome` |
| Email verification | 6-digit code | 6-digit code | 6-digit code at first sign-in (seeded demo admin is pre-verified) |
| Extra check | none | **credential review by an admin** | none |
| Home | patient dashboard (unchanged) | awaiting approval: application status only. Approved: doctor workspace | admin workspace + doctor applications summary |

All three use **one login API** (`POST /api/auth/login`). Each sign-in page sends `portal` = `patient`, `doctor` or `admin`; an account used on the wrong page gets "This is a doctor account. Please use the doctor sign-in." The portal is checked only **after** the password is correct, so the message never tells a stranger which emails exist.

## Two independent checks

```
           email verified?          credential application approved?
patient    required to sign in      (not applicable)
doctor     required to sign in      required for ANY clinical feature
admin      required to sign in      (not applicable)
```

- **Email verification** (`users.email_verified_at`) proves the person controls the email address.
- **Credential approval** (`doctor_applications.status = 'approved'`) means an AIRA administrator reviewed the registration number, council, qualifications and uploaded documents.

They are stored and enforced separately. A doctor with a verified email but a pending application can sign in, see their application and answer information requests, and nothing else.

> **What "approved" means.** AIRA is not connected to any official medical council register (for example the NMC's Indian Medical Register). Approval is a manual review by an AIRA administrator, and every screen, email and directory record says so. It is not an authoritative registry check.

## Email verification (6-digit code)

| Rule | Value | Setting |
|---|---|---|
| Code length | 6 digits, cryptographically random (`secrets.randbelow`) | |
| Expiry | 10 minutes | `AIRA_OTP_TTL_MINUTES` |
| Use | once; requesting a new code retires older ones | |
| Wrong guesses | 5 per code, then the code is locked | `AIRA_OTP_MAX_ATTEMPTS` |
| Resend cooldown | 60 seconds | `AIRA_OTP_RESEND_COOLDOWN_SECONDS` |
| Codes per hour | 5 | `AIRA_OTP_MAX_PER_HOUR` |
| Storage | HMAC-SHA256 of the code keyed with `AIRA_SECRET_KEY`; the code itself is never stored | |

Flow: register → "check your email" page → enter code → signed in. Signing in to an unverified account (including accounts that existed before this feature) sends a fresh code (if the cooldown allows) and opens the same page. A login token issued before verification existed stops working for unverified accounts.

### Where the email goes

| `AIRA_EMAIL_BACKEND` | Behaviour |
|---|---|
| `console` (default) | **Simulated delivery.** The full email, including the code, is printed in the backend terminal / `logs/backend.log` as `AIRA EMAIL (development: not actually sent)`. Nothing leaves the computer. |
| `smtp` | **Real delivery** through an SMTP server. |

SMTP settings (in `backend/.env`):

```
AIRA_EMAIL_BACKEND=smtp
AIRA_EMAIL_FROM=AIRA <your.address@example.com>
AIRA_SMTP_HOST=smtp.gmail.com
AIRA_SMTP_PORT=587
AIRA_SMTP_USERNAME=your.address@example.com
AIRA_SMTP_PASSWORD=<an app password, never your normal password>
AIRA_SMTP_USE_TLS=true        # STARTTLS on 587
AIRA_SMTP_USE_SSL=false       # set true (and port 465) for implicit TLS instead
```

For Gmail, turn on 2-step verification and create an **app password** (Google Account → Security → App passwords). Restart AIRA after changing `.env`. If the mail server fails, the account is still created, the error is logged and audit-logged, and the user can press **resend code**. SMTP delivery is covered by an automated test with a simulated server; it has **not** been tested against a real mail provider in this project because no credentials were available.

## Doctor registration

Four steps: **account** (name, email, mobile, password) → **professional details** (registration number, medical council, qualifications, specialisation, years of experience, optional hospital and city) → **documents** → **review and declaration**.

Validation (browser first, then repeated on the server):

- registration number: 3–50 letters, digits, `/`, `-`, `.`; spaces removed and upper-cased before saving;
- **duplicate check**: the same registration number at the same council cannot be used twice (also enforced by a database unique constraint);
- phone: 7–15 digits, optional `+`;
- experience: whole number 0–70; specialisation from AIRA's 15 specialities;
- the declaration must be ticked.

### Credential documents

| Rule | Value |
|---|---|
| Types | registration certificate (**required**), degree certificate, government photo ID, other |
| Formats | PDF, JPG, PNG; the file's **contents** are checked (`%PDF-`, JPEG and PNG signatures), so a renamed `.exe` is refused |
| Size / count | 5 MB each (`AIRA_DOCTOR_DOCUMENT_MAX_MB`), at most 6 per application (`AIRA_DOCTOR_DOCUMENT_MAX_FILES`) |
| Storage | `backend/storage/doctor_documents/application_<id>/<random name>`: a **separate private folder** from patients' reports (`storage/uploads`), never read by the AI, folder `0700`, files `0600`, git-ignored |
| Access | only administrators, through `GET /api/admin/doctor-applications/{id}/documents/{doc}`; every view is audit-logged; sent with `Cache-Control: no-store` and `nosniff`. There is no public URL, and the doctor who uploaded a file cannot download it again |
| Integrity | SHA-256 of each file is recorded |

Account, application, documents, directory entry and first history event are written in **one transaction**; if anything fails, the rows are rolled back and the files already written are deleted.

## Application statuses

```
pending ──approve──▶ approved ──suspend──▶ suspended ──reinstate──▶ approved
   │  ╲
   │   ╲──request info──▶ needs_info ──doctor resubmits──▶ pending
   │                          │
   └──reject──▶ rejected ◀────┘  (final)
```

| Status | Doctor can | Admin can |
|---|---|---|
| `pending` | see status, add documents | approve, reject, request information |
| `needs_info` | see the request, add documents, correct details, resubmit | reject |
| `approved` | use clinical features | suspend |
| `rejected` | see the reason | (final) |
| `suspended` | see the reason | reinstate |

Rejecting, requesting information and suspending need a **reason of at least 10 characters**; the doctor sees it on screen and in the email. Approving needs at least one document plus a registration number and council. An admin cannot decide their own application.

Every action is recorded three times:

1. **verification history** (`doctor_application_events`): who, when, from → to status, note. Shown to the doctor and the admin;
2. **audit log** (`audit_logs`): `admin.doctor_application.approve|reject|request_info|suspend|reinstate`, `admin.view_doctor_application`, `admin.view_doctor_document`, `auth.register_doctor`, `doctor_application.add_documents|resubmit`;
3. **email** to the doctor: received (after email verification), resubmission received, approved, not approved (with reason), more information needed (with request), suspended (with reason), access restored. A failed email never undoes a decision; the admin is told and the audit entry records `email_sent: false`.

Approval also marks the doctor's directory entry `verified` (with the honest source text above), so patients can find them. Rejection or suspension hides it again. The older directory **verify** button refuses entries linked to a doctor account whose application isn't approved.

## Enforcement (backend)

`app/auth/deps.py`:

- `get_current_user`: valid token **and** active account **and** verified email; the user is re-read from the database on every request, so suspensions and deactivations take effect immediately, even for an open session;
- `ensure_clinical_access` / `require_clinician`: admin, or doctor with status `approved`. Otherwise `403 {"code": "doctor_not_approved", "doctor_status": …}`;
- `resolve_patient_access` calls `ensure_clinical_access` first for non-patients, then applies patient consent.

Protected that way: `/api/doctor/*` (patient list, patient record, review queue, review notes), doctor access to `/api/consultations/{id}` and `/recommendation`, `/api/reports/{id}/file`, `/api/analytics/system` (and `/me` for staff). The React route guards and navigation mirror the rule only for convenience; the tests call the API directly to prove the server refuses on its own.

## Existing accounts and migrations

| Migration | What it does to existing data |
|---|---|
| `0005_email_verification` | Marks **only** the six seeded demo accounts (`admin`, `doctor`, `priya`, `arjun`, `rahul`, `ananya` `@aira.demo`, listed explicitly) as email-verified. Every other account stays unverified and gets a code at its next sign-in. |
| `0006_doctor_applications` | Creates an **approved** application only for `doctor@aira.demo`. Every other existing doctor account gets a **pending** application (pre-filled from its directory entry) and loses clinical access until an admin approves it. |

Admin-created doctor accounts and accounts switched to the doctor role also get a pending application. The demo seed adds a fictional pending applicant, `dr.ravi@aira.demo`, with two clearly stamped sample PDFs.
