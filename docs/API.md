# AIRA REST API

Base URL: `http://localhost:8000/api`. Interactive OpenAPI docs: **http://localhost:8000/docs**.

Authentication: `Authorization: Bearer <access_token>` (from `/auth/login` or `/auth/verify-email`). Every authenticated request also requires a **verified email**.
Roles: **P** = patient, **D** = doctor (any review status), **D✓** = doctor whose credential application is **approved**, **A** = admin.
See [ACCOUNTS_AND_VERIFICATION.md](ACCOUNTS_AND_VERIFICATION.md) for the rules behind these endpoints.

Structured errors: some 4xx responses carry `{"detail": {"code": "...", "message": "..."}}`. Codes: `email_not_verified`, `wrong_portal`, `otp_invalid`, `otp_expired`, `otp_locked`, `otp_missing`, `otp_cooldown` (+`retry_after`), `otp_rate_limited`, `already_verified`, `email_unavailable`, `doctor_not_approved` (+`doctor_status`), `no_application`.

## Auth
| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/auth/register` (alias `/auth/register/patient`) | public | Create a patient account (requires `consent_data_processing: true`). Inserts `users` + `patients` + 2 `consent_records` in one transaction. **Does not log in**: returns `{verification_required, email, email_sent, message}` and emails a 6-digit code |
| POST | `/auth/register/doctor` | public | `multipart/form-data`: `full_name, email, password, phone, registration_number, medical_council, qualifications, specialty_code, years_experience, hospital?, city?, declaration=true`, repeated `document_types` + `documents` (PDF/JPG/PNG, ≤5 MB, ≤6, one `registration_certificate` required). Creates user + pending application + documents + unverified directory entry in one transaction. 409 on duplicate email or registration number+council, 413/415/422 on invalid files |
| POST | `/auth/verify-email` | public | `{email, code}` → JWT + user (marks the email verified; doctors also get "application received" email) |
| POST | `/auth/resend-verification` | public | `{email}` → generic message; 429 within the 60 s cooldown or after 5 codes/hour |
| POST | `/auth/login` | public | `{email, password, portal?: patient\|doctor\|admin}` → JWT. 403 `wrong_portal` if the account type does not match the sign-in page; 403 `email_not_verified` (and a new code is emailed) if the email is unconfirmed |
| GET | `/auth/me` | any | Current user, including `email_verified` and (doctors) `doctor_status` |

## Doctor application (self-service)
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/doctor-application/options` | public | Specialities, medical councils, document types and file limits for the registration form |
| GET | `/doctor-application` | D | The doctor's own application: status, reason, details, document list (no download), history |
| POST | `/doctor-application/documents` | D | Add documents (`multipart`: `document_types`, `documents`) while `pending` or `needs_info` |
| POST | `/doctor-application/resubmit` | D | `{note?, phone?, registration_number?, medical_council?, qualifications?, specialty_code?, years_experience?, hospital?, city?}`; only when `needs_info`; returns the application to `pending` |

## Patient profile & history
| Method | Path | Role | Description |
|---|---|---|---|
| GET / PATCH | `/patients/me` | P | Profile, lifestyle, emergency contact, consent to share with doctors |
| GET | `/history` | P | Conditions, allergies, medications |
| POST | `/history/{conditions\|allergies\|medications}` | P | Add entry |
| PUT / DELETE | `/history/{kind}/{id}` | P | Update / delete own entry |

## Consultations (AIRA conversation)
| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/consultations` | P | Start a consultation |
| GET | `/consultations` | P | List own consultations |
| GET | `/consultations/{id}` | P (own) / D (consented) / A | Full detail: messages, symptoms, assessments, doctor note |
| POST | `/consultations/{id}/messages` | P | Run one pipeline turn and return `TurnOut` (JSON) |
| POST | `/consultations/{id}/messages/stream` | P | Same pipeline, streamed as **Server-Sent Events** |
| POST | `/consultations/{id}/complete` | P | Mark completed (summary indexed into patient memory) |
| POST | `/consultations/{id}/reopen` | P | Continue an earlier (completed) conversation; all previous messages stay in context |
| GET | `/consultations/{id}/recommendation` | P (own) / D (consented) / A | Latest doctor recommendation: urgency, suggested specialty, matching directory listings |
| DELETE | `/consultations/{id}` | P | Delete own consultation (and its memory vectors) |

Message body: `{"content": "I have a cough", "input_mode": "text" | "voice", "language": "en"?}`

SSE events (`data: {...}` lines):
```
{"type":"stage","stage":"received|safety_precheck|patient_context|knowledge|reasoning|safety_review|saving","label":"…"}
{"type":"context","patient_context":{…}}
{"type":"knowledge","sources":[{"title","section","source_name","source_url","score"}]}
{"type":"result","data":TurnOut}
{"type":"error","detail":"…"}
```

`TurnOut`: `user_message`, `assistant_message` (with `meta`: reply, follow_up_questions, intent, risk_level, red_flags, sources, patient_context_used, history_updates, timings, model), `consultation`, `symptoms`, `assessment` (or null), `history_updates`, `recommendation`.

`recommendation` (also on `ConsultationDetail`): `{needed, urgency: routine|soon|urgent|emergency, reason, specialty: {code, name}, doctors: [directory listings, verified first], directory_note, disclaimer, basis}`. For `emergency`, `doctors` is always empty: emergency guidance replaces routine referrals.

## Voice
| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/voice/transcribe` | any | multipart `audio` (webm/ogg/mp4/wav/aiff…), optional `language` → `{text, language, language_probability, duration, model}` |

## Safety
| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/safety/check` | any | `{text, age?}` → deterministic risk level + red flags (no LLM) |

## Medical knowledge (RAG)
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/knowledge/search?q=…&k=5` | any | Semantic retrieval (the exact passages AIRA would use) |
| GET | `/knowledge/documents` | any | Indexed documents and vector count |
| POST | `/knowledge/reindex?force=false` | A | Embed new/changed documents |
| POST | `/knowledge/documents` | A | Upload a `.md`/`.txt` knowledge document |

## Medical reports
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/reports` | P | List own reports |
| POST | `/reports` | P | multipart: `file`, `title`, `report_type`, `report_date?`, `notes?` (text extracted from PDF/TXT/MD/CSV) |
| GET | `/reports/{id}/file` | P (own) / D (consented) / A | Download |
| DELETE | `/reports/{id}` | P | Delete (file + memory vectors) |

## Doctor
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/doctor/patients` | D✓, A | Patients (doctors: consented only) |
| GET | `/doctor/patients/{id}` | D✓, A | Profile, history, consultations, reports (audit-logged) |
| GET | `/doctor/review-queue` | D✓, A | Unreviewed moderate/high/emergency consultations |
| POST | `/doctor/consultations/{id}/review` | D✓, A | `{note}` — add a review note |

Doctors whose application is not approved get `403 {"code": "doctor_not_approved"}` from every endpoint above, and from doctor access to `/consultations/{id}`, `/consultations/{id}/recommendation`, `/reports/{id}/file` and `/analytics/system`.

## Appointments
Times are ISO 8601 with a time-zone offset (the browser sends its own; the server stores UTC). P = patient, D✓ = approved doctor (their own calendar and appointments only).

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/appointments/doctors?specialty=` | P | Bookable doctors: active accounts with an **approved** credential application, with specialty, practice and next free time |
| GET | `/appointments/doctors/{doctor_id}` | P | One bookable doctor and their open future slots (next 14 days); 404 for unapproved doctors |
| POST | `/appointments` | P | `{slot_id, reason?, consultation_id?, share_records}` → 201. 409 if the slot was just taken, blocked or past; 409 (with "call 112") if the linked consultation has emergency risk; emails patient and doctor |
| GET | `/appointments` | P | Own appointments. The doctor's assessment, follow-up instructions and date appear only once the appointment is completed; clinical observations never |
| POST | `/appointments/{id}/cancel` | P (own) | `{reason?}`; only before the start time; the slot is reopened |
| GET | `/doctor/calendar?from=&to=` | D✓ | Own slots (open/blocked/booked, with patient name) and appointments in a period of up to six weeks |
| POST | `/doctor/availability` | D✓ | `{start, end, duration_minutes}` (15/20/30/45/60, at most 12 h, up to 90 days ahead) → `{created, skipped}`; overlapping or past slots are skipped |
| POST | `/doctor/availability/block` | D✓ | `{start, end}` → blocks the open slots in the period; booked slots are kept |
| PATCH | `/doctor/slots/{id}` | D✓ | `{status: open\|blocked}` (not for booked slots) |
| DELETE | `/doctor/slots/{id}` | D✓ | Remove an open or blocked slot |
| GET | `/doctor/appointments` | D✓ | Own appointments, with patient name, age and the doctor's notes |
| GET | `/doctor/appointments/{id}` | D✓ (own) | One appointment |
| GET | `/doctor/appointments/{id}/workspace` | D✓ (own) | Appointment + `records_access` (`appointment`, `general` or null) and, only where consent allows: profile, history, linked consultation (AI-generated content), up to 5 earlier consultations, reports. Audit-logged |
| PUT | `/doctor/appointments/{id}/notes` | D✓ (own) | `{clinical_observations, doctor_assessment, follow_up_instructions, follow_up_date}`; not for cancelled appointments; can amend after completion |
| POST | `/doctor/appointments/{id}/complete` | D✓ (own) | booked → completed; the patient is emailed and can then see the assessment and follow-up |
| POST | `/doctor/appointments/{id}/cancel` | D✓ (own) | `{reason?}`; the patient is emailed; the slot becomes blocked |

`GET /analytics/system` (admins and approved doctors) also returns `appointments`: counts by status.

## Doctor directory
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/specialties` | any | The 15 specialties AIRA can recommend |
| GET | `/doctors?specialty=&city=&include_demo=true` | any | Directory listings: **verified** and clearly labelled **demo** records only (unverified are never shown) |
| GET | `/admin/doctors` | A | All listings including unverified and inactive |
| POST | `/admin/doctors` | A | Add a listing (`full_name, specialty_code, qualifications, registration_number, hospital, address, city, state, phone, email, consultation_info, languages, verification_status: unverified|demo`) |
| PUT | `/admin/doctors/{id}` | A | Edit (editing a verified listing resets it to unverified) |
| POST | `/admin/doctors/{id}/verify` | A | `{verification_source}` — requires a registration number; demo records cannot be verified; records who/when. 409 for entries linked to a doctor account whose application is not approved (use the application review instead) |
| DELETE | `/admin/doctors/{id}` | A | Deactivate (kept for audit) |

## Admin
| Method | Path | Role | Description |
|---|---|---|---|
| GET / POST | `/admin/users` | A | List / create users. `role` must be `doctor` or `admin` (patients self-register so consent comes from them). Doctor accounts also get a linked, unverified directory profile (`specialty_code, registration_number, qualifications, hospital, city`) in the same transaction |
| PATCH | `/admin/users/{id}` | A | Activate/deactivate, doctor⇄admin role (switching to doctor creates a pending application). Admin-created doctors also get a pending application and must verify their email at first sign-in |

## Admin: doctor applications
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/admin/doctor-applications?status=` | A | All applications (review queue order), optionally filtered |
| GET | `/admin/doctor-applications/summary` | A | Count per status |
| GET | `/admin/doctor-applications/{id}` | A | Full application, documents, history, `allowed_actions` (audit-logged) |
| GET | `/admin/doctor-applications/{id}/documents/{doc_id}` | A | The private file (inline, `no-store`, audit-logged) |
| POST | `/admin/doctor-applications/{id}/approve` | A | `{reason?}`; needs ≥1 document, registration number and council |
| POST | `/admin/doctor-applications/{id}/reject` | A | `{reason}` (≥10 characters) |
| POST | `/admin/doctor-applications/{id}/request-info` | A | `{reason}` (≥10 characters) → `needs_info` |
| POST | `/admin/doctor-applications/{id}/suspend` | A | `{reason}` (≥10 characters), approved only |
| POST | `/admin/doctor-applications/{id}/reinstate` | A | suspended → approved |

Every decision returns the updated application plus `email_sent`, adds a history event and an audit entry, and emails the doctor. Invalid transitions return 409.
| GET | `/admin/audit?limit=&action=` | A | Audit log |
| POST | `/admin/retention/purge` | A | Apply audit-log retention policy |

## Analytics & system
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/analytics/me` | P, D✓, A | Patients: own trends; staff: system-wide |
| GET | `/analytics/system` | D✓, A | Totals, top symptoms, risk distribution, daily/monthly counts |
| GET | `/health` | public | Status of database, LLM, vector DB, speech |
