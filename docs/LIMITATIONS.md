# Known limitations & future work

## Clinical / AI
- **Not clinically validated.** The LLM (Qwen3-8B, 4-bit) can be wrong, miss nuance or hallucinate. The safety rules reduce risk but are keyword-based and conservative: they can both over-trigger and miss unusual phrasing.
- **Knowledge base is small.** It has 34 summarised topics written for this prototype, paraphrasing public guidance, and they have not been clinically reviewed. Questions outside these topics rely on the model's general knowledge (the prompt tells it to say so). A real system would ingest full clinical guidelines with clinician curation.
- **Red-flag rules are English-first.** For non-Latin-script languages, the rules run on an LLM-produced English rendering and on the extracted English symptom names. Latin-script languages (Spanish, French and so on) are not translated, so their red flags rely on the LLM's extraction. A bad translation could hide a red flag.
- **Local model latency.** A reply takes roughly 10–40 seconds on an M1 Pro, depending on length (the first reply also loads the model). Live stage streaming makes the wait visible, but tokens are not streamed.
- **Confidence values** come from the model's stated likelihood (low, moderate or high). They are not calibrated probabilities.

## Features
- **Reports:** text is extracted from PDF, TXT, MD and CSV files. There is **no OCR** for scanned PDFs or images, and no structured parsing of lab values.
- **Multilingual:** conversation works in any language Qwen3 supports, and speech recognition in any language Whisper supports. The UI text itself is English only (no i18n). Read-aloud uses the browser's voices, whose quality depends on the OS.
- **Doctor role:** reviewing consultations, booking-based appointments with clinical notes and follow-up instructions are supported. There is no doctor–patient messaging or prescribing, by design.
- **Consultation summary** is updated on every turn by the LLM. There is no separate end-of-consultation summarisation call.

## Engineering
- **Embedded Qdrant** allows only one process at a time, so run a single backend instance. Switching to a Qdrant server (`docker run qdrant/qdrant`) removes this limit.
- **Migrations:** implemented with Alembic (see database/README.md). There is no automated backup before each migration; take a `pg_dump` before upgrading a database that holds real data.
- **Tokens** are stored in `localStorage` (prototype). Production should use HttpOnly cookies and CSRF protection.
- **Deployment** is a local script. Docker Compose and Kubernetes manifests are future work, and the architecture already separates the services to allow this.

## Fine-tuning, doctor directory and memory
- **Fine-tuning scope:** one epoch of QLoRA (rank 8, top 16 layers) on about 2,000 licensed examples. This adapts style and behaviour; it is not a medical-grade model. The automatic evaluation (`finetune/results/`) measures similarity to trusted references and simple safety behaviours, **not clinical accuracy**. Packaging needs a 4-bit → 16-bit → 4-bit round trip (Ollama no longer loads LoRA adapters), so a same-route baseline is used for fair comparison.
- **Doctor directory:** contains only **demo (fictional)** records until an administrator adds real doctors and verifies them against an official register. AIRA cannot verify doctors automatically, and the specialty is suggested by keyword rules (with the LLM as one vote), not clinically validated triage.
- **Specialty rules** are keyword-based (English). Unusual phrasing may fall back to General Medicine, which is the safe default.
- **Repetition guard** adds a second LLM call when the model copies its previous reply. Those turns take about twice as long (around 50 s observed).
- **Conversation memory** compresses messages older than the last 10 into question→answer pairs. Nuance in long free-text answers can be shortened (each answer is capped at about 220 characters in the compressed part).
- **Rule-based history detection** recognises about 35 common conditions and explicit allergy statements. Other conditions rely on the LLM's extraction, which must still be grounded in the patient's words.
- **Migrations** are tested on PostgreSQL (real database, temporary databases) and SQLite (tests). Downgrades exist for every migration, but the back-filled consent rows in 0004 are removed on downgrade.

## Findings from live testing
See `AIRA_FINAL_AUDIT.md` §7 for the current, evidence-based list. Key points:
- Both the original and the fine-tuned model are unreliable in emergencies on their own; aira relies on deterministic rules, which remove questions and lead with "call 112".
- Model dose statements are not filtered by code; only an asthma/NSAID caution is enforced.
- The model can misread report reference ranges (observed once).
- Performance drops sharply on battery with Low Power Mode on.

## Appointments
- **Internal calendar only.** There is no Google Calendar or other external calendar sync, no clinic map or location search, and no video consultation; appointments are recorded in AIRA's own database.
- **Times** are entered and shown in the browser's own time zone and stored in UTC. There are no automatic reminders, and notifications use the same email backend as verification codes (console in the local setup, so nothing is actually sent).
- **Completion** is the doctor's action; AIRA does not check that the visit took place, and the doctor can complete or amend notes at any time.
- **Only approved AIRA doctor accounts can be booked.** The 14 fictional directory listings cannot receive appointments; in the demo, Dr. Meera Iyer (`doctor@aira.demo`) is the bookable doctor.
- **Doctor notes are free text.** There is no structured diagnosis coding, e-prescription or referral letter.

## Accounts and doctor verification

- **Doctor approval is a manual admin review.** AIRA is not connected to the NMC or any state medical council register, so it cannot confirm that a registration number is real. The UI, emails and directory say this.
- **Email delivery is simulated by default** (codes printed in the backend log). Real delivery needs SMTP settings in `backend/.env`; the SMTP code path is tested with a simulated server only, because no mail credentials were available during development.
- Uploaded documents are not virus-scanned or OCR-read; admins view them in the browser.
- No rate limiting on sign-in or registration apart from the email-code limits; no password reset by email yet (the same code service could support it).
- Seven local patient accounts created before email verification existed must confirm their email (code in the backend log) at their next sign-in. Any doctor account other than `doctor@aira.demo` that existed before this change needs admin approval again.
- The doctor-application status shown in an open browser tab updates when the doctor opens "my application" or reloads; there are no live push notifications.
