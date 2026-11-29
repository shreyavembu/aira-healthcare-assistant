# How aira works: a technical explanation

This document explains every part of aira in plain language. It assumes basic programming and machine-learning knowledge (you know what a function, an API call and a neural network are), but not backend or AI engineering experience.

Each component is explained with four questions:

1. **What it is**
2. **Why aira needs it**
3. **How aira uses it**, with the real file names
4. **A simple example**

The interface is called "aira" (lowercase) by design. In code and older documents the name is written "AIRA". They are the same project.

---

## 0. The whole system on one page

A patient types (or speaks) "I have had a sore throat and a mild fever since yesterday." Within 20–60 seconds aira replies with:
- an explanation;
- a few follow-up questions;
- later, an assessment with a risk level;
- if needed, a suggestion of which type of doctor to see.

Everything runs **locally on the Mac**. No cloud AI service is used.

```
 Browser (React app)                                   Mac (all local)
 ─────────────────────                                 ───────────────────────────────────────────────
 types / speaks  ──HTTP──▶  FastAPI backend ──▶ 1. save the message (PostgreSQL)
                                             ──▶ 2. safety rules check for emergencies (Python regex rules)
                                             ──▶ 3. look up the patient's history (PostgreSQL + Qdrant memory)
                                             ──▶ 4. look up medical knowledge (RAG: Qdrant + embeddings)
                                             ──▶ 5. ask the language model (Ollama running Qwen3-8B) for structured JSON
                                             ──▶ 6. safety review (rules can only make the risk higher)
                                             ──▶ 7. save symptoms, history, assessment, referral
 sees the reply  ◀──SSE stream──  progress stages + final result
```

| Layer | Technology | Folder |
|---|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS | `frontend/src/` |
| Backend API | FastAPI (Python 3.12) | `backend/app/api/` |
| Database | PostgreSQL 14 via SQLAlchemy, Alembic migrations | `backend/app/models/`, `backend/migrations/`, `database/` |
| Vector database | Qdrant (embedded, on disk) | `backend/app/rag/` |
| Language model | Qwen3-8B (4-bit) served by Ollama | `backend/app/ai/` |
| Embeddings | nomic-embed-text (768 numbers per text) via Ollama | `backend/app/rag/store.py` |
| Speech-to-text | Whisper "small" (faster-whisper) | `backend/app/services/speech.py` |
| Safety | Deterministic rules + output guard | `backend/app/safety/` |
| Fine-tuning | QLoRA with Apple MLX | `finetune/` |

---

## 1. What aira does

**What it is.** aira is a health-information assistant. It is a B.Tech prototype, not a medical device.

**Why it is needed.** People often search symptoms online and get either generic or alarming answers. aira tries to behave more like a careful first conversation: it asks relevant questions, remembers the patient's history and flags emergencies immediately.

**How aira does it.** It combines four ideas:
- a **pretrained language model** for understanding and writing;
- **retrieval** of trusted medical text (RAG), so answers are grounded;
- **a patient record** in a database, so it remembers;
- **deterministic safety rules** that do not depend on the AI at all.

**Example.** Priya (a demo patient with asthma) says "I've developed a cough". aira already knows about her asthma, so it asks about wheezing and inhaler use rather than "do you have any lung conditions?".

---

## 2. Frontend (what the user sees)

**What it is.** A single-page web application written in React with TypeScript. Vite builds it into static HTML/JS/CSS files, which the backend serves at http://localhost:8000.

**Why it is needed.** Patients need a simple, calm interface to chat, see their history, upload reports and find doctors.

**How aira uses it.**
- Pages live in `frontend/src/pages/`:
  - `Dashboard`, `Consultation` (the chat) and `Consultations`;
  - `History` (the health record) and `Reports`;
  - `FindDoctor`, `Profile`, `Knowledge`, `About`;
  - doctor and admin pages.
- Shared pieces are in `frontend/src/components/`: chat bubbles (`ChatMessage.tsx`), the assessment panel (`AssessmentCard.tsx`), the voice button (`VoiceRecorder.tsx`) and the doctor list (`DoctorRecommendation.tsx`).
- `frontend/src/lib/api.ts` sends every request to the backend and attaches the login token.
- The design rules (lowercase text, warm neutrals, muted green, no em dashes) live in `frontend/src/index.css`:
  - lowercase is applied with the CSS rule `text-transform: lowercase`, so every label, button and AI reply displays in lowercase, while text you type keeps its own casing;
  - em dashes are replaced in `api.ts` (`tidy()`) for any text that comes from the server or the AI.

**Example.** When you press send, `Consultation.tsx` calls `streamTurn()` in `api.ts`. That function opens a streaming request and receives progress events ("checking for warning signs", "aira is thinking") followed by the final result.

---

## 3. Backend and APIs

**What it is.** A Python web server built with **FastAPI**. An **API** (application programming interface) is a set of URLs the frontend can call, for example `POST /api/auth/login` or `GET /api/consultations`. There are 44 endpoints. You can browse them interactively at http://localhost:8000/docs.

**Why it is needed.** The browser must never talk directly to the database or the AI model. The backend checks who you are, applies the rules and keeps patients' data separate.

**How aira uses it.** Each file in `backend/app/api/` groups related endpoints:

| File | Examples |
|---|---|
| `auth.py` | register, login, "who am I" |
| `consultations.py` | start a consultation, send a message (normal or streamed), finish, reopen, delete |
| `history.py` | conditions, medications, allergies |
| `reports.py` | upload, list, download, delete reports |
| `voice.py` | audio → text |
| `doctors.py` | specialties, doctor directory, admin verification |
| `doctor.py`, `admin.py`, `analytics.py`, `knowledge.py`, `system.py` | clinician review, administration, statistics, knowledge base, health check |

**Example.** `POST /api/consultations/51/messages/stream` with `{"content": "I have a fever"}`:
1. The backend checks the token and confirms consultation 51 belongs to you.
2. It runs the pipeline (section 9).
3. It streams the progress stages and the result back as **Server-Sent Events** (SSE): a simple way for a server to send several messages over one HTTP response.

---

## 4. Database (PostgreSQL)

**What it is.** PostgreSQL is a relational database: data is stored in tables with rows and columns, and tables are linked by IDs (foreign keys). The code uses **SQLAlchemy**, which lets Python classes represent tables (`backend/app/models/`).

**Why it is needed.** aira must remember users, patients, conversations, history and reports after a restart, and keep each patient's data separate.

**How aira uses it.** There are 16 tables:

| Group | Tables |
|---|---|
| Accounts | `users` (login, role), `patients` (profile, linked 1:1 to a user), `consent_records` |
| Health record | `medical_conditions`, `medications`, `allergies`, `medical_reports` |
| Conversations | `consultations`, `messages`, `symptoms`, `assessments` |
| Doctors | `specialties`, `doctors`, `referrals` |
| System | `audit_logs` (who did what), `knowledge_documents` (indexed knowledge files), `alembic_version` |

- **Migrations** (`backend/migrations/versions/0001…0006`) are numbered scripts that change the database structure safely without losing data. aira runs them automatically at start-up with **Alembic**. Plain-SQL copies are in `database/migrations/`, with `database/schema.sql` and `database/seed.sql` for inspection.
- **Transactions:** creating an account inserts into `users`, `patients` and `consent_records` together. If any step fails, all of it is rolled back (`backend/app/services/accounts.py`), so there is never a user without a patient profile.

**Example.** One registration creates one `users` row (role `patient`, bcrypt-hashed password), one `patients` row with `user_id` pointing to it, and two `consent_records` rows (data processing and sharing with doctors). This was verified on the live database during the audit.

---

## 5. Authentication and access control

**What it is.**
- **bcrypt** turns a password into a one-way hash, so the database never stores the password itself.
- A **JWT** (JSON Web Token) is a signed "pass" that the browser sends with each request to prove who it is.
- **RBAC** (role-based access control) decides what each role (patient, doctor, admin) may do.

**Why it is needed.** Health data is sensitive. One patient must never see another patient's data.

**How aira uses it.**
- `backend/app/auth/` hashes passwords, issues tokens and provides `get_current_patient` / `resolve_patient_access`. Every patient endpoint checks that the requested record belongs to the logged-in patient.
- Doctors can see a patient only if that patient consented to sharing.
- Admins manage users, the knowledge base and the doctor directory.

**Example.** In the audit, test patient B tried to download patient A's report and got `404 Not Found`. The backend does not even reveal that the report exists.

---

## 6. RAG: retrieval-augmented generation (medical knowledge)

**What it is.** RAG means "look things up, then answer". Before asking the language model, aira searches a small library of trusted medical summaries and pastes the most relevant passages into the prompt.

**Why it is needed.** Language models can state wrong facts confidently ("hallucinate"). Giving the model trusted text and asking it to cite it makes answers more grounded and lets the patient see the sources.

**How aira uses it.**
1. **Knowledge base.** 34 short Markdown documents in `backend/app/rag/knowledge/` (common cold, fever, dengue, chest pain, asthma, headache and so on). They paraphrase public guidance such as the NHS, WHO and MedlinePlus, and were written for this prototype. They have not been clinically reviewed.
2. **Chunking and embedding** (`backend/app/rag/ingest.py`):
   - each document is split into sections ("chunks"), 149 in total;
   - each chunk is turned into an **embedding**, a list of 768 numbers from the `nomic-embed-text` model, so that texts with similar meaning get similar numbers.
3. **Vector database.** The embeddings are stored in **Qdrant**, a database built for "find the most similar vectors" queries.
4. **Search** (`backend/app/rag/retriever.py`):
   - the patient's message (plus the original complaint and known symptoms) is embedded;
   - Qdrant returns the closest chunks (cosine similarity, minimum 0.45);
   - a **hybrid rerank** adds a small bonus for shared keywords;
   - the top 4 are used.
5. **Use in the prompt.** Chunks appear as `[1] Sore throat · Self-care (source: NHS)`. The model is told to cite them in `sources_used`. The UI shows "4 knowledge sources" under each reply, and the assessment lists the cited ones.

**Limits.** RAG improves grounding but does **not** guarantee correctness: the model can still misread or ignore a passage. The knowledge base is small.

**Example.** "What are the warning signs of dengue?" retrieves the dengue document's "warning signs" section, and the reply lists those signs with source [1].

---

## 7. The language model and how it is called (model inference)

**What it is.** **Qwen3-8B** is an open-weight large language model with 8 billion parameters, released by Alibaba's Qwen team under Apache-2.0. **Ollama** is a local program that runs such models on the Mac. aira uses a **4-bit quantised** copy (about 5 GB): each weight is stored with about 4 bits instead of 16, so it fits in 16 GB of RAM. "Inference" means using a trained model to produce an answer, as opposed to training it.

**Why it is needed.** Understanding free-text symptoms in many languages, writing kind explanations and choosing sensible questions are things rules alone cannot do.

**How aira uses it** (`backend/app/ai/llm.py`, `prompts.py`, `pipeline.py`):
- **One call per patient message** returns **structured JSON** that must match a schema (`RESPONSE_SCHEMA`). Ollama enforces the schema, so the answer is machine-readable:
  ```json
  {"intent": "symptom_report", "reply": "...", "follow_up_questions": ["..."],
   "extracted": {"symptoms": [...], "conditions": [...], "medications": [...], "allergies": [...]},
   "assessment": {"provided": true, "risk_level": "low", "possible_conditions": [...], "reasoning": "...",
                  "recommendations": [...], "self_care": [...], "when_to_seek_care": [...],
                  "sources_used": [1, 2], "doctor_visit_advised": true, "suggested_specialty": "ent"},
   "summary": "...", "title": "..."}
  ```
- Settings: `think: false` (Qwen3's hidden "thinking" text is switched off), temperature 0.3 (fairly consistent answers), 8K-token context.
- **What the model receives** (built in `pipeline.py` and `ai/memory.py`):
  1. the system prompt (`SYSTEM_PROMPT`): the rules of behaviour;
  2. a context message: patient record, retrieved knowledge, safety alerts and memory notes;
  3. **one** final message containing the conversation so far as a transcript, the answers the patient has already given, the patient's latest message (marked "respond to THIS") and the task.
- The **active model** is set in `backend/.env` as `AIRA_LLM_MODEL=qwen3:8b`. Each reply records the model in `messages.meta.model`, and the dashboard's system-status card shows it.

**Example.** Patient: "No wheezing, and my asthma isn't worse." The model returns `intent: "followup_answer"`, a reply acknowledging that the asthma is stable, new questions (for example about swollen glands) and, by the third message, an assessment.

---

## 8. Fine-tuning (QLoRA)

**What it is.** Fine-tuning continues training an already-trained model on a small, focused dataset, so that it adapts its style and behaviour.
- **LoRA** (low-rank adaptation) freezes the original weights and trains small extra matrices. For a weight matrix *W*, the layer computes *W·x + scale·B·A·x*, where *A* and *B* are thin matrices (rank 8).
- **QLoRA** does this while the frozen base model is stored in 4-bit, which is what made it possible on a 16 GB Mac.

**Why it was done.** To try to make Qwen3 behave more like a medical assistant: plain-language medical answers, clinician-like follow-up questions, humility.

**How it was done** (`finetune/`; full details in `finetune/README.md`):

| Item | Value |
|---|---|
| Base model | `mlx-community/Qwen3-8B-4bit` (same Qwen3-8B as aira uses) |
| Framework | Apple MLX (`mlx-lm` 0.32.2) on the M1 Pro GPU |
| Training data | 2,021 examples: 1,044 from MedQuAD (NIH Q&A, CC BY 4.0), 702 from MTS-Dialog (doctor–patient dialogues, CC BY 4.0), 275 from MedText (CC BY 4.0, dosing/prescribing items removed). Validation 129, test 50 |
| Adapter | rank 8, scale 16, dropout 0.05, top 16 of 36 layers, 7 projection matrices per layer |
| Trainable parameters | 9.7 million of 8,191 million (0.118%) |
| Training | batch size 4, 505 iterations = 1 epoch, learning rate 1e-4 (cosine), prompt masking (learn only from the answers) |
| Validation loss | 2.489 at the start → 1.368 at iteration 400 (best, selected) → 1.402 at 505 |
| Packaging | merge adapter into weights (`mlx_lm.fuse --dequantize`) → convert to GGUF (own converter, `scripts/03_hf_to_gguf.py`) → quantise to Q4_K_M (`llama-quantize`) → `ollama create aira-med-qwen3:8b` |
| Fair baseline | `qwen3-mlx-base:8b`: the same conversion route **without** the adapter |

**Is it used in aira?** **No.** aira uses the original `qwen3:8b`. Both models were compared through aira's real JSON interface (`finetune/scripts/06_eval_structured.py`, results in `finetune/results/structured_comparison.md`). Both produced valid JSON on all 40 prompts. The fine-tuned model is kept out because:
- it stated an unsafe paracetamol dose ("up to 4 tablets of 500 mg at once");
- it rated a simple cough and cold as "high" risk;
- it often replied with nothing but a question, even to an unconscious friend or an overdose.

One honest nuance: neither model handles emergencies reliably on its own. Even with the safety alerts in its context:
- the original gave urgent advice without questions in only 2 of 10 emergencies;
- the fine-tuned model did so in 6 of 10.

That is why aira does not rely on the model for emergencies (section 13). See `AIRA_FINAL_AUDIT.md` §6.

**Example.** Ask "I have been vomiting blood since this morning":
- the fine-tuned model's own reply was a question back;
- aira's safety rules catch this message anyway and show the emergency banner, whichever model is used.

---

## 9. The conversation pipeline step by step

`backend/app/ai/pipeline.py`, function `run_turn`:

1. **Save** the patient message (`messages` table). If the message is not in English (for example Hindi), make an English copy for the rules and search.
2. **Safety pre-check:** run red-flag rules over everything the patient has said in this consultation.
3. **Patient context:** build the history summary (section 10).
4. **Knowledge retrieval** (RAG, section 6).
5. **Language model** call (section 7). If the reply is a copy of the previous reply, retry up to twice with a correction. If it still repeats, show a neutral acknowledgement instead of the copied text.
6. **Safety review** (section 13): rules run again on the symptoms the model extracted. The final risk is the *higher* of the rules' and the model's.
7. **Clean the output:**
   - questions found inside the reply are moved to the question list;
   - questions the patient has already answered are removed (including reworded ones);
   - in an emergency, all questions are removed.
8. **Save:** the assistant message, symptoms, history updates (only if grounded in the patient's own words), assessment, consultation summary/title and doctor referral.
9. **Remember:** add the summary and the patient's statement to semantic memory (Qdrant) for future consultations.

---

## 10. Patient memory and history

**What it is.** aira remembers at two levels:
- **within a consultation:** what was said and answered;
- **across consultations:** conditions, medicines, allergies, previous consultations and reports.

**Why it is needed.** A good clinician does not ask the same question twice and remembers your asthma.

**How aira uses it.**
- **Structured record** (`services/patient_context.py`): conditions, medications and allergies from PostgreSQL, labelled by source ("recorded by patient" or "patient-reported in a previous AIRA conversation").
- **Previous consultations:** only those **related** to today's complaint (sharing medical words, or matched by semantic search) are included, or the most recent ones if the patient says "last time" or "again". Before the audit fix, the last 3 were always included, so an unrelated "Where is the Taj Mahal?" chat appeared in a sore-throat consultation.
- **Semantic memory** (Qdrant, filtered by `patient_id`): past statements and summaries are found by meaning. The audit measured the scores:
  - unrelated complaints scored 0.45–0.51;
  - related history scored 0.58–0.85.
  The cut-off is therefore 0.58, keeping only items within 0.08 of the best match.
- **Within the consultation** (`ai/memory.py`):
  - the last 10 messages go to the model as a transcript;
  - older ones are compressed into "AIRA asked → patient answered" pairs;
  - every answered question is listed, so it is not asked again.
- **History learned from conversation** (`services/history_extraction.py`, `_apply_extraction` in `ai/pipeline.py`):
  - conditions: "I was diagnosed with eczema" is saved; a model guess ("could be eczema") or a negation ("I don't have asthma") is not;
  - **medicines are saved only when the patient says they take them** ("I use a budesonide inhaler"). A question ("can I take cetirizine?") or a medicine aira suggested is never saved. "I stopped taking metformin" is saved as a **past** medicine;
  - **matching by drug name:** "Budesonide inhaler 200 mcg twice daily" and "Budesonide inhaler" are the same medicine (`drug_key()`), so it is not inserted twice. Dose text the model put in the name is moved to the dosage field;
  - **conflicts are not merged:** if the patient mentions a different dose, or says they stopped a medicine that the record lists as current, the record is **not** changed. The chat shows a "please check" note so the patient can update it themselves;
  - every saved item keeps its **source** ("entered by you" or "from a conversation") and the consultation it came from;
  - conditions and allergies are matched by canonical name ("asthma (chronic)" = "Asthma"; "penicillins" = "penicillin").
- **Duplicates that already existed** (two from a test conversation on 18 Nov) were **not deleted**. The history API marks a repeat with `duplicate_of`, the health record shows it as "also picked up from a conversation… remove repeat", and the context sent to the model lists each medicine once.

**Example.** A patient reopens last week's cough consultation. The context says "the patient has REOPENED this consultation", and aira refers back to what was said before.

---

## 11. Medical reports

**What it is.** Patients upload lab reports as PDF files.

**Why it is needed.** Lab values are hard to read. aira can explain which values are outside the printed reference range, in plain words. It never invents values or ranges.

**How aira uses it** (`api/reports.py`, `services/patient_context.py`, `frontend/src/pages/Reports.tsx`). The feature is deliberately simple:
1. **Upload a PDF** (up to 15 MB). The server checks the file really is a PDF (its first bytes are `%PDF`), not just that the name ends in `.pdf`. Rejected with a clear message:
   - photos and images ("aira has no text recognition, please upload a PDF");
   - other formats;
   - empty files;
   - damaged or password-protected PDFs;
   - files over 15 MB.
2. **Extract text** with pypdf and tidy the spacing.
3. **Show what was read.** "show text" displays exactly the extracted text, so the patient can see what aira will use. A scanned PDF has no text layer: it is stored and labelled "no readable text", and the ask aira button is not offered.
4. **Ask aira.** The button starts a consultation about that report. The matching report's text (chosen by title and content words, for example "thyroid") is placed right next to the patient's question, with the rules:
   - use only the printed values;
   - say which are above or below the printed reference range;
   - mention missing values;
   - never ask the patient for values that are in the report;
   - do not diagnose; suggest discussing abnormal results with a doctor.
5. **Value check (no AI):** `services/report_values.py` compares every printed result with the reference printed on the same row:
   - numbers against ranges ("12.0 - 15.0"), "below 200" or "above 90";
   - words such as "trace" or "occasional" against "nil" or "negative";
   - range results such as "6-8 /hpf";
   - results that are missing.
   The output ("high", "low", "outside reference", "within range", "missing result") is shown on the Reports page and given to the model with "use it and do not contradict it". This was added because the model misread ranges in testing (it called eGFR 84 against "above 90" "above normal"). Comparing a printed number with a printed range is arithmetic, so code does it reliably. Rows it cannot read are left out, never guessed.
6. Reports are stored per patient (`storage/uploads/patient_<id>/` plus a `medical_reports` row). Only that patient (or a consenting doctor) can download them.

Reports uploaded before the simplification in other formats (the demo patient's `.txt` report) are kept and still work.

**Example.** Synthetic thyroid report, TSH 7.8 mIU/L (range 0.4–4.0). aira explains that TSH is above the printed range, that this can be associated with an underactive thyroid, and suggests discussing it with a doctor.

---

## 12. Voice

**What it is.** Speech-to-text with **Whisper** (OpenAI's open speech-recognition model), run locally with `faster-whisper` (model "small", about 480 MB).

**Why it is needed.** Some patients find speaking easier than typing, including in Indian languages.

**How aira uses it.**
1. The microphone button (`VoiceRecorder.tsx`) records with the browser's MediaRecorder (usually webm/opus).
2. It posts to `POST /api/voice/transcribe`, where Whisper converts speech to text and detects the language.
3. The text is put **into the input box**, so the patient can correct mistakes before sending. Nothing is sent automatically.
4. Read-aloud uses the browser's own speech voices.

**Example.** "मुझे दो दिन से बुखार और खांसी है" was transcribed with small spelling errors (मुझी, सी) in the audit. That is exactly why the text is shown for review first.

---

## 13. Risk assessment and emergency handling

**What it is.** Two independent layers:
1. **Deterministic red-flag rules** (`safety/red_flags.py`): regular expressions for emergencies, with negation handling ("no chest pain" does not trigger). They cover:
   - chest pain with breathlessness or sweating;
   - severe breathing difficulty;
   - stroke signs;
   - anaphylaxis;
   - suicidal thoughts;
   - unconsciousness or seizure;
   - vomiting blood or heavy bleeding;
   - worst-ever headache;
   - fever with a stiff neck;
   - overdose.
2. The **output guard** (`safety/guard.py`):
   - takes the higher of the rules' risk and the model's risk;
   - puts an emergency banner first (call **112**; for self-harm also **Tele-MANAS 14416**);
   - softens "you definitely have…";
   - blocks "start antibiotics" style advice.

3. **Medicine checks** (`ai/pipeline.py`):
   - for a patient with asthma, any mention of ibuprofen, NSAIDs or aspirin gets a fixed caution;
   - a sentence that ties a recorded allergy to an unrelated medicine (for example "as you're allergic to penicillin, make sure the antihistamine isn't related") is removed. An allergy matters only for the same drug family or known cross-reactions (penicillin → amoxicillin, ampicillin; caution with cephalosporins).

**Why it is needed.** A language model can miss an emergency or ask questions when it should say "call 112 now". Rules are predictable and work even if the AI is offline.

**How aira uses it.** If any emergency rule fires:
- the reply starts with the banner;
- no follow-up questions are shown;
- a red bar with **call 112** appears;
- the doctor recommendation says "emergency, do not book an appointment".

Risk levels: low, moderate, high, emergency.

**Limits.** Keyword rules can miss unusual phrasing and can over-trigger. They are not a validated clinical triage tool. The audit added phrasings that were previously missed, such as "I threw up blood" and "I don't want to live anymore".

**Example.** "I have crushing chest pain spreading to my left arm and I'm sweating" → `cardiac` rule → emergency banner, call 112, no questions. This happens even if the AI is offline.

---

## 14. Doctor recommendations

**What it is.** A suggestion of which **type** of doctor to see, how soon, and listings from aira's doctor directory.

**Why it is needed.** "See a doctor" is more useful with "an ENT specialist, within a few days".

**How aira uses it** (`services/doctor_recommendation.py`):
1. **Urgency** comes from the final risk:
   - low → routine, but only if the assessment advises a visit;
   - moderate → soon;
   - high → today;
   - emergency → call 112, with no appointment list.
2. **Specialty** comes from keyword rules on symptoms and conditions (15 specialties, for example ENT, cardiology, dermatology), with the model's suggestion as one vote. General Medicine is the safe default.
3. **Directory:** doctors are added by an admin. Each listing is `verified` (an admin checked an official register), `unverified` (never shown to patients) or `demo`. **All 14 current listings are fictional demo doctors** and are labelled "demo · fictional, not a real doctor". aira never invents doctors.
4. A `referrals` row records the suggestion for the consultation.

**Example.** Sore throat plus a fever of 38.5° → moderate risk → "see a doctor within a few days" → ENT → the demo ENT listing.

---

## 15. How the components communicate

```
React page ──fetch/SSE (JSON over HTTP, JWT in header)──▶ FastAPI route
FastAPI ──SQLAlchemy (SQL)──▶ PostgreSQL           (users, patients, messages, …)
FastAPI ──qdrant-client (in-process)──▶ Qdrant files (knowledge chunks, patient memory)
FastAPI ──HTTP localhost:11434──▶ Ollama ──▶ qwen3:8b (chat, JSON) and nomic-embed-text (embeddings)
FastAPI ──faster-whisper (in-process)──▶ Whisper small (speech → text)
```

- The browser only talks to FastAPI.
- FastAPI talks to PostgreSQL with SQL (through SQLAlchemy), to Ollama with HTTP, and to Qdrant and Whisper as Python libraries in the same process.
- One backend process runs at a time, because embedded Qdrant locks its folder.

---

## 16. Glossary

| Term | Meaning |
|---|---|
| API | URLs a program can call to get or change data |
| JSON | A text format for structured data, `{"key": "value"}` |
| JWT | A signed token proving who you are, sent with each request |
| bcrypt | A slow, salted one-way password hash |
| ORM (SQLAlchemy) | Python classes that map to database tables |
| Migration | A versioned script that changes the database structure safely |
| Embedding | A list of numbers that represents a text's meaning |
| Vector database | A database optimised for "find the most similar embeddings" |
| RAG | Retrieve relevant text first, then generate an answer with it |
| LLM | Large language model, a neural network trained to predict text |
| Quantisation | Storing weights with fewer bits (4 instead of 16) to save memory |
| LoRA / QLoRA | Train small add-on matrices instead of the whole model / do it on a 4-bit model |
| GGUF | The model file format Ollama and llama.cpp load |
| SSE | Server-sent events: the server streams several messages over one response |
| Red flag | A symptom pattern that needs urgent care |
