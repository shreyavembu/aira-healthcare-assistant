# AIRA — Architecture

## 1. Overview

```mermaid
flowchart LR
  subgraph Client["Frontend — React + Vite (browser)"]
    UI[Consultation UI<br/>text + mic] --- Dash[Dashboard · History · Reports<br/>Analytics · Doctor · Admin]
  end
  subgraph Server["Backend — FastAPI (Python)"]
    API[REST + SSE API<br/>JWT auth · RBAC · audit] --> PIPE[AIRA conversation pipeline]
    PIPE --> SAFE[Safety layer<br/>red-flag rules + output guard]
    PIPE --> CTX[Patient context builder]
    PIPE --> RAG[RAG retriever]
    PIPE --> LLMP[LLM provider interface]
    API --> STT[Speech-to-text service]
  end
  subgraph Local["Local services / storage"]
    PG[(PostgreSQL<br/>patients, history,<br/>consultations, audit)]
    QD[(Qdrant embedded<br/>medical_knowledge<br/>patient_memory)]
    OL[Ollama<br/>Qwen3-8B · nomic-embed-text]
    WH[Whisper small<br/>faster-whisper]
    FS[(Local file storage<br/>medical reports)]
  end
  UI -- HTTPS/JSON, SSE --> API
  CTX --> PG
  CTX --> QD
  RAG --> QD
  LLMP --> OL
  QD -. embeddings .-> OL
  STT --> WH
  API --> FS
```

A single FastAPI process serves the API **and** the built React app at `http://localhost:8000`, so the whole system is one URL.

## 2. Conversation pipeline (per patient message)

Implemented in `backend/app/ai/pipeline.py` (`run_turn`). Each stage is streamed to the UI as a Server-Sent Event, so the patient sees AIRA working through the stages live.

```mermaid
flowchart TD
  A[Patient message<br/>typed, or voice → Whisper STT] --> B[Store message]
  B --> T[Language normalisation<br/>non-Latin scripts → English rendering via LLM]
  T --> C[Safety pre-check<br/>deterministic red-flag rules on original + English text]
  C --> D[Retrieve patient history<br/>structured record + semantic memory]
  D --> E[Retrieve medical knowledge<br/>hybrid vector search, top-k chunks]
  E --> F[Pretrained LLM — Qwen3 8B<br/>structured JSON output]
  F --> G[Safety review<br/>rules re-run on extracted English symptoms,<br/>risk escalation, output guard]
  G --> H[Persist<br/>symptoms · history updates · assessment · summary · memory index]
  H --> I[Response to UI<br/>reply + follow-up questions + assessment + sources]
```

### 2.1 What the LLM decides (structured output)

The model is asked for a JSON object that follows a strict schema (`app/ai/prompts.py`, enforced by Ollama's structured outputs):

| Field | Purpose |
|---|---|
| `intent` | symptom_report · followup_answer · general_question · history_update · greeting · other |
| `language` | detected language of the patient's message; AIRA replies in that language |
| `reply` | the conversational answer |
| `follow_up_questions` | **0–3 targeted questions**, including medical-history questions when relevant, never re-asking known facts |
| `needs_more_info` | whether AIRA is still gathering information |
| `extracted.symptoms` | name (in English), duration, severity, onset |
| `extracted.conditions / medications / allergies` | only what the patient explicitly stated → saved into Medical History |
| `assessment` | possible explanations (likelihood + rationale), risk level, reasoning, recommendations, self-care, when to seek care, cited source numbers |
| `summary`, `title` | running summary, used later as patient memory |

This one call covers the reference architecture's *"NLP / intent / symptom understanding → determine whether more information is needed → ask follow-up questions → AI-assisted reasoning"* stages. Using a single call keeps latency practical on a laptop.

### 2.2 Context given to the LLM

1. **System prompt**: role, consultation method, safety rules, and extraction rules.
2. **Patient record**: age, sex and lifestyle; active and resolved conditions; allergies; current medications; the last 3 consultation summaries; and semantically relevant older consultations and report excerpts.
3. **Symptoms captured so far** in this consultation.
4. **Retrieved knowledge**: numbered excerpts with their source names.
5. **Safety alerts** from the deterministic rules.
6. **The last 14 conversation messages**, which make the consultation multi-turn.

### 2.3 Retrieved knowledge vs. generated reasoning

- Retrieved passages are numbered `[n]`. The LLM lists which ones it used (`sources_used`), and the UI shows them under **"Retrieved medical knowledge"**, with links to the original public sources.
- The model's own reasoning appears separately as **"AI reasoning (generated)"**.
- Possible conditions are always shown as **"Possible explanations (not a diagnosis)"**, with a likelihood of low, moderate or high.

## 3. Components

### 3.1 LLM provider
`app/ai/llm.py` defines an `LLMProvider` protocol with `chat`, `embed` and `health` methods. `OllamaProvider` is the default. Switching to another model is a config change (`AIRA_LLM_MODEL`). Switching provider (OpenAI, Azure OpenAI, vLLM) means implementing the protocol and registering it in `get_llm()`. Nothing is trained or fine-tuned.

**Model choice.** The target machine is an Apple M1 Pro with 16 GB of unified memory. Qwen3-8B at 4-bit quantization (Q4_K_M) takes about 5 GB, leaving room for the OS, browser, Whisper and the database. It is strongly multilingual (including Indian languages) and follows JSON schemas reliably. Qwen3's "thinking" mode is disabled (`think: false`) for speed; the schema asks for explicit reasoning fields instead.

### 3.2 RAG — medical knowledge
- **Documents:** `backend/app/rag/knowledge/*.md` holds 34 concise summaries paraphrasing public patient guidance from NHS, WHO, CDC and MedlinePlus. They cover colds, flu, fever, cough, asthma, chest pain, heart attack, stroke, dengue, malaria, typhoid, diabetes, hypertension, anaphylaxis, mental-health crisis, emergency signs and more. Front matter stores the title, source name and source URL.
- **Chunking:** documents are split by markdown heading, then by size (~900 characters with 150 characters of overlap). Each chunk is prefixed with "Title — Section".
- **Embeddings:** `nomic-embed-text` (768 dimensions) via Ollama, using its `search_document:` and `search_query:` task prefixes.
- **Vector DB:** Qdrant in embedded local mode (`backend/storage/qdrant`), with cosine similarity. It is the same engine and client API as a Qdrant server, so moving to a server is a one-line change (`QdrantClient(url=...)`).
- **Retrieval:** the query combines the current message, the presenting complaint, known symptoms and active conditions. The top 12 vector hits are reranked by adding a small keyword-overlap bonus, and the top 4 above a 0.45 threshold are kept.
- **Ingestion:** incremental. Each document's content is hashed, so unchanged files are skipped. It runs automatically at startup and from Admin → Knowledge base, and admins can upload new `.md` or `.txt` documents.

### 3.3 Patient memory
- **Structured memory (PostgreSQL):** conditions, allergies, medications and consultation summaries. Every turn includes this in the LLM context, so a returning patient never has to repeat their history.
- **Learning from conversation:** when a patient says "I have asthma", the LLM extracts it and AIRA adds it to Medical History with `source = conversation` (the UI labels it). The patient can edit or delete these entries.
- **Semantic memory (Qdrant `patient_memory`):** consultation summaries and uploaded report text are embedded. Every query is filtered by `patient_id`, which isolates each patient's data. The most relevant past records for the current complaint are added to the context.

### 3.4 Safety layer
`app/safety/red_flags.py` holds deterministic, conservative rules for emergencies:
- cardiac chest pain, severe breathing difficulty, stroke (FAST signs), anaphylaxis, suicide or self-harm, unconsciousness or seizure, serious bleeding, thunderclap headache, fever with meningitis signs, poisoning;
- urgent situations: chest pain alone, high fever, dengue warning signs, fever in an infant, pregnancy warning signs, severe abdominal pain, dehydration;
- moderate: fever lasting three days or more.

The rules handle negation ("no chest pain" does not trigger). They run twice: before the LLM, on the raw text, and after it, on the LLM-extracted **English** symptom names. The second pass gives the rules coverage for conversations in other languages.

`app/safety/guard.py` then constrains the output:
- final risk = **max(LLM risk, rule risk)**, so rules can only escalate, never downgrade;
- emergencies put an explicit emergency instruction (call 112) at the top of the reply, suppress casual follow-up questions, and create an assessment record;
- definitive-diagnosis wording ("you definitely have…") is softened, and advice to start prescription-only drugs is rewritten as "ask a doctor whether…";
- if the LLM is **offline**, the safety rules still run and still show emergency guidance.

### 3.4a Multilingual support
If a message is mostly in a non-Latin script (Hindi, Tamil, Telugu, Bengali, Arabic, Chinese and so on), `app/ai/language.py` asks the LLM for a short English rendering. That rendering is used for **knowledge retrieval**, because the embedding model is English-centric, and for the **deterministic safety rules**. The patient still receives the reply in their own language, and extracted symptoms are always stored in English. On the M1 Pro, a Hindi turn takes about 30 seconds end to end.

### 3.5 Speech-to-text
`faster-whisper` (a CTranslate2 build of OpenAI Whisper) runs the `small` model with int8 on the CPU. It is multilingual with automatic language detection and handles a 5-second clip in about 2 seconds on an M1 Pro. The browser records with `MediaRecorder`, the backend transcribes, and the text goes into the input box so the patient can review it before sending. It then enters exactly the same pipeline, with `input_mode = voice`. Replies can be read aloud with the browser's speech synthesis.

### 3.6 Security and privacy (prototype level)
- bcrypt password hashing; JWT bearer tokens (HS256, secret from `.env`).
- Role-based access control: patient, doctor, admin.
- Patient data isolation: every patient endpoint resolves the patient from the token. Doctors can only see patients who consented to share. Vector memory queries are always filtered by patient.
- Consent is captured at registration and can be changed in Profile.
- An audit log records logins, failed logins, record views by staff, uploads, deletions and admin actions. A retention purge applies the configured retention period.
- No secrets are hard-coded; all configuration comes from `AIRA_*` environment variables.
- The AI runs locally, so no health data is sent to external AI services.

See [docs/SECURITY_PRIVACY.md](docs/SECURITY_PRIVACY.md) for what a real deployment would additionally require. **AIRA does not claim HIPAA or GDPR compliance.**

### 3.7 Conversation memory and continuity
`backend/app/ai/memory.py` builds a **layered context** instead of sending the whole conversation every turn:

| Layer | What is sent | Why |
|---|---|---|
| Recent turns | the last 10 messages, word for word | normal chat flow |
| Earlier turns | older messages compressed into *"AIRA asked → patient answered"* pairs | long conversations fit the context window without forgetting answers |
| Already-answered questions | every question the patient has answered | the prompt forbids repeating them, and code removes any that slip through (`_similar`) |
| Running summary | the consultation summary, updated each turn | continuity after a reopen |
| Patient record | stored history labelled by source; previous consultations labelled *"AI-assisted, NOT confirmed diagnoses"*; doctor review notes; uploaded reports (full text when the patient asks about a report) | separates the current complaint from background history |
| Semantic memory | patient statements, consultation summaries and report excerpts from Qdrant, always filtered by `patient_id` | recall of older, relevant details ("on 3 Oct you said…") |

- **Reopening:** `POST /consultations/{id}/reopen` reopens a completed consultation, and `reopened_at` (migration 0002) tells the model that time has passed.
- **Grounded history extraction:** `services/history_extraction.py` saves a condition, allergy or medication only if it appears un-negated **in the patient's own words**, so AI guesses are never stored as history. A rule-based detector catches explicit statements the LLM misses (for example "I was diagnosed with eczema").
- **Repetition guard:** if the model copies its previous reply (a failure seen with the real model), the pipeline retries once with a corrective instruction.

### 3.8 Doctor recommendations
`backend/app/services/doctor_recommendation.py` works in three steps:
1. **Need and urgency come from the final risk level.** emergency → *emergency services only, no doctor list*; high → *see a doctor today*; moderate → *within a few days*; low → only if the assessment advises a visit.
2. **The specialty comes from transparent keyword rules** over the symptoms, the patient's words and their conditions. The LLM's `suggested_specialty` (restricted to 15 codes) counts as one extra vote; children are routed to paediatrics.
3. **Doctors are looked up in the `doctors` table**: active listings only, *verified* first, the patient's city first. *Unverified* listings are never shown, and *demo* listings are labelled fictional. The AI never generates names.

Each recommendation is stored in `referrals` (urgency, specialty, reason and the matched evidence).

### 3.9 Database migrations
Tables are created and changed only by **Alembic migrations** (`backend/migrations/versions/0001–0007`), run by `init_db()` at startup. The original database was stamped as `0001` after a schema-identity check, so no data was lost. Readable SQL is in `database/`, generated from the code. See [database/README.md](database/README.md).

### 3.10 Medical fine-tuning (experimental)
`finetune/` holds a reproducible **QLoRA** pipeline (Apple MLX) that adapts Qwen3-8B on licensed medical data:
- **MedQuAD**: NIH consumer-health Q&A;
- **MTS-Dialog**: clinician history-taking questions;
- **MedText**: symptom presentations, with prescribing items removed.

The adapter is merged, converted to GGUF and served by Ollama as `aira-med-qwen3:8b` for evaluation, using the same template as the base model. Following the evaluation, the application uses the base `qwen3:8b`; the fine-tuned model is not used. RAG is unchanged and still supplies cited facts. Fine-tuning shapes *how* the model answers; RAG supplies *what* it cites. See [finetune/README.md](finetune/README.md) for datasets, licences, method and the base-vs-fine-tuned evaluation.

### 3.11 Accounts and doctor verification
Patients verify their email with a 6-digit code (stored only as an HMAC hash, with expiry, attempt limits and resend cooldown). Doctors register with professional details and documents; an administrator approves, rejects or requests more information, and only approved doctors can call clinical endpoints (enforced in the backend). In the local setup, emails are written to the backend log. See [docs/ACCOUNTS_AND_VERIFICATION.md](docs/ACCOUNTS_AND_VERIFICATION.md).

### 3.12 Appointments and doctor workspace
- **Availability.** An approved doctor declares times in *My Calendar* (a date, a time range and a consultation length of 15–60 minutes). The backend splits the range into `appointment_slots`, skipping any that overlap existing slots. Periods or single slots can be blocked, reopened or removed (booked slots cannot be removed).
- **Booking.** Patients see only doctors whose credential application is **approved** and whose account is active, and only **open future** slots. Booking claims the slot with one conditional `UPDATE … WHERE status = 'open'`, so exactly one of two simultaneous requests succeeds; `appointments.slot_id` is UNIQUE as a second guard. Nothing is booked until the patient confirms. A booking linked to a consultation whose risk is **emergency** is refused with "call 112".
- **From the AI recommendation.** When AIRA recommends a type of doctor (non-emergency), the recommendation offers *Book Appointment*, which opens the booking page with the suggested specialty and the consultation pre-filled. The recommendation never books by itself.
- **Consent.** A doctor may open a patient's AIRA records (profile, history, consultations, reports) if the patient gave **general** consent in their profile, or ticked **share** when booking *with that doctor* (`appointments.share_records`; ends if the appointment is cancelled). This is checked in the same `resolve_patient_access` rule that protects every record endpoint.
- **Doctor workspace.** `/doctor/appointments/{id}` shows the reason for the visit, and, where consent allows, the linked AIRA consultation (labelled AI-generated), the health record, earlier consultations and reports. The doctor writes **clinical observations** (doctor-only), an **assessment** and **follow-up instructions** with an optional follow-up date, then marks the appointment completed.
- **Patient view.** After completion the patient sees the doctor's assessment and follow-up (labelled "Written by Dr. …") under My Appointments, on the dashboard and on the linked consultation; private observations are never sent to the patient. Booking, cancellation and completion send notification emails (console backend in the local setup).

## 4. Mapping to the reference architecture

| Reference layer | Proposed technology | AIRA implementation | Notes |
|---|---|---|---|
| Frontend | React / Next.js / Three.js | **React 19 + Vite + TypeScript + Tailwind** | 3D avatar not included |
| Voice input | — | **Whisper (faster-whisper) + MediaRecorder** | local, multilingual |
| Backend | FastAPI / Node.js | **FastAPI** | modular routers and services |
| NLP / symptom understanding | — | **Qwen3-8B structured extraction** | intent, symptoms, history, follow-ups |
| Database | PostgreSQL | **PostgreSQL 14** (SQLAlchemy 2 + Alembic migrations, SQLite fallback) | readable SQL in `database/` |
| Vector DB | Pinecone / Qdrant | **Qdrant (embedded)** | same API as a Qdrant server |
| Medical knowledge | RAG | **34 curated documents → chunks → embeddings → Qdrant** | cited sources |
| AI / LLM | OpenAI / Azure OpenAI | **Ollama + Qwen3-8B**, pluggable provider (a QLoRA fine-tuned variant was evaluated but is not used) | offline, no API cost |
| Safety / risk | — | **Deterministic rules + output guard + LLM risk** | rules can only escalate |
| Storage | AWS S3 / MinIO | **Local filesystem** (`backend/storage/uploads`) | behind one module, easy to swap for S3/MinIO |
| Auth & authorization | Auth, RBAC | **JWT + bcrypt + roles** | patient / doctor / admin |
| Consent, audit, retention | Consent mgmt, audit logs, retention policy | **Consent flags, `audit_logs`, retention purge** | |
| Encryption | End-to-end encryption | Local only; see the security doc for TLS and at-rest encryption steps | not claimed |
| Analytics | Trends | **Analytics page** (Recharts) | per patient or system-wide |
| Deployment | Docker + Kubernetes | **`start_aira.command`** (single machine) | containerization is future work |
| Cloud | AWS / Azure / GCP | **Local Mac** | not required for the prototype |

## 5. Request flow example — "I have asthma and now I have a cough"

1. The UI calls `POST /api/consultations/{id}/messages/stream`.
2. Safety pre-check: no red flags.
3. Context: the patient's record (for Priya, asthma is already stored, along with her salbutamol and budesonide inhalers).
4. RAG retrieves "Cough — Cough with asthma", "Asthma — Signs of an asthma attack", and similar passages.
5. The LLM returns follow-up questions such as how long the cough has lasted, whether there is wheezing, and how often the reliever inhaler is needed. It extracts `cough` as a symptom and `asthma` as a condition; asthma is added to the record only if it wasn't already stored.
6. Safety review: no flags, so the LLM's risk level is kept.
7. The symptom, any new history item and the running summary are stored, and the summary is indexed into patient memory.
8. The UI shows the reply with numbered questions, "used your history", the knowledge sources, and the symptoms panel.
