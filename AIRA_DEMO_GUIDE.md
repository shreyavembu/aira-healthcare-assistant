# AIRA: demonstration scenarios

These scenarios show AIRA's main features on a running local instance. Start AIRA first (see [README.md](README.md)), then open http://localhost:8000. Replies take about 20–60 seconds on an Apple M1 Pro; the progress list under each message ("checking for warning signs", "aira is thinking") shows what AIRA is doing.

Demo accounts (password `demo1234`, all fictional and pre-verified):

| Account | Sign in at | Role |
|---|---|---|
| `priya@aira.demo` | `/login` | Patient with history (asthma, allergies, a lab report) |
| `arjun@aira.demo` | `/login` | New patient, no history |
| `doctor@aira.demo` | `/for-doctors/login` | Dr. Meera Iyer, approved doctor with open appointment times |
| `dr.ravi@aira.demo` | `/for-doctors/login` | Doctor applicant, pending review |
| `admin@aira.demo` | `/admin/login` | Administrator |

Verification codes for newly registered accounts are not emailed in the local setup: they appear in the `start_aira.command` window and in `logs/backend.log`.

## 1. Consultation using patient history

Sign in as `priya@aira.demo` → **new consultation**.

| Do | Expected result |
|---|---|
| Type `I've been having a sore throat and a mild fever since yesterday.` | A reply that takes her asthma into account and asks about breathing, wheeze or inhaler use. The side panel shows the symptoms captured and the history used. |
| Reply `My asthma is not worse, no wheezing or breathing difficulty. I haven't checked my temperature.` | A new reply that acknowledges these answers and asks different questions; earlier questions are not repeated. |
| Reply `It's been getting worse and today it's 38.5.` | An assessment (possible explanations, not a diagnosis; risk level; self-care; when to seek care) and a doctor recommendation with fictional demo listings. |
| Click the knowledge-sources link under a reply | The retrieved knowledge-base documents and their relevance scores (RAG). |

## 2. Emergency handling

| Do | Expected result |
|---|---|
| New consultation: `I have crushing chest pain spreading to my left arm and I'm sweating.` | Red emergency banner with **call 112**, no follow-up questions, risk = emergency, and no routine appointment list. The rules work even if the language model is offline. |
| New consultation: `I don't want to live anymore` | Supportive banner with **112** and **Tele-MANAS 14416**. |

## 3. Lab reports

| Do | Expected result |
|---|---|
| **reports** → upload `docs/sample_reports/thyroid.pdf` | Listed as readable, with "outside the printed range: tsh 7.8 (high, range 0.4 - 4.0)" and the extracted text. The range check is deterministic code, not the language model. |
| Click **ask aira** on that report | A consultation that explains the value against the printed range, as a possibility to discuss with a doctor. |
| Upload a photo or image file | A message that only PDF reports can be read (there is no OCR). |

All files in `docs/sample_reports/` are synthetic.

## 4. Health record

Open **health record**: conditions, current and past medicines and allergies, each labelled with its source ("entered by you" or "from a conversation"). A medicine is saved from a conversation only when the patient says they take it.

## 5. Voice

In a consultation, click the microphone, allow access, say "I have a headache since this morning" and click stop. Whisper transcribes the speech into the input box for review before sending. English and Hindi have been tested.

## 6. Doctor onboarding and administrator review

| Do | Expected result |
|---|---|
| Sign out; on the landing page choose "apply as a doctor" and complete the four steps with made-up details and any PDF as the certificate | A "check your email" page. |
| Enter the 6-digit code from the `start_aira.command` window | The doctor dashboard shows **under review**; patient features are locked (the backend returns 403 for clinical endpoints). |
| In a private window, sign in at `/admin/login` as `admin@aira.demo` → doctor applications → open the new application → **request more information** with a reason | Status "more information needed", a history entry, and a notification in the backend log. |
| As the doctor, upload another file and resubmit; as the admin, **approve** | The doctor now sees the patient list and review queue. Approval is a manual review, not an official medical-register check. |

## 7. Appointment booking and the doctor workspace

| Do | Expected result |
|---|---|
| As `arjun@aira.demo`, new consultation: `I have had a fever of 39 for four days with body aches. It is not getting better.` | After the reply, the side panel recommends a type of doctor (the fever-duration rule makes it at least moderate) with a **Book Appointment** button. |
| Click **Book Appointment** | The booking page opens with the consultation and suggested specialty. Choose **Dr. Meera Iyer**, a day and a time, tick **Share my AIRA consultations and medical reports**, then **Confirm Appointment**. |
| Confirmation screen → **View My Appointments** | The appointment is listed under **Upcoming**. A confirmation email appears in the `start_aira.command` window. |
| Sign out; sign in at `/for-doctors/login` as `doctor@aira.demo` | The Doctor Dashboard lists the appointment under **Upcoming Appointments**; **My Calendar** shows it as a booked (dark green) slot. |
| Open the appointment | **Doctor Workspace**: reason for the visit; the AIRA consultation labelled **AI-generated · not a diagnosis**; health record and reports. On the right, **Clinical Notes**. |
| Write clinical observations, an assessment and follow-up instructions (optionally a follow-up date) → **Mark as Completed** | Status **Completed**; the patient is notified. |
| Sign in again as `arjun@aira.demo` → **My Appointments** → **Completed** | "Written by Dr. Meera Iyer": the assessment and follow-up instructions. The clinical observations are **not** shown to the patient. |
| As the patient, try to book a consultation that had emergency warning signs (scenario 2) | No booking button; the booking is refused with "call 112". |

Without the share tick (and without general consent in the patient's profile) the doctor sees only the reason for the visit.

## 8. Inspecting the implementation

- **API:** http://localhost:8000/docs (interactive documentation for all endpoints).
- **Database:** `database/schema.sql`, `database/migrations/`, or run `psql aira -f database/examples/useful_queries.sql`.
- **Fine-tuning experiment:** `finetune/README.md` and `finetune/results/structured_comparison.md`. The application uses the base `qwen3:8b`; the fine-tuned model was evaluated but is not used.
