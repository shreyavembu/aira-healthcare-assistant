# AIRA — AI-Powered Healthcare Assistant

AIRA (AI Interactive Medical Assistant) is an individual B.Tech mini-project prototype (CDS 421, Sai University). A patient describes a health concern by text or voice; AIRA asks relevant follow-up questions, uses the patient's stored history and a curated medical knowledge base (RAG), and gives a structured assessment with a risk level. Deterministic safety rules detect emergencies independently of the language model. Separate portals serve patients, doctors (after an administrator approves their credentials) and administrators.

AIRA runs locally on a Mac: the language model is served by Ollama, and no paid cloud AI APIs are used.

> **AIRA is a decision-support prototype. It is not a medical device, has not been clinically validated, does not diagnose and does not replace a qualified healthcare professional.**

**Final report:** submitted separately through the university (not included in this repository). **Demo video:** `aira-demo.mp4` in release [v1.0](https://github.com/shreyavembu/aira-healthcare-assistant/releases/tag/v1.0).

---

## Main features

- **Patient consultations by text or voice** (English and Hindi tested), with follow-up questions that are not repeated and a structured assessment with a risk level (low, moderate, high, emergency).
- **Emergency handling:** deterministic red-flag rules show a "call 112" banner (and Tele-MANAS 14416 for self-harm), remove follow-up questions, and work even when the language model is offline.
- **Retrieval-augmented answers** from 34 curated health-guidance documents (NHS, WHO, MedlinePlus summaries), with cited sources.
- **Patient memory:** health record (conditions, medicines, allergies) and relevant earlier consultations are used in new conversations.
- **Lab reports:** PDF upload, text extraction and a deterministic check of each value against its printed reference range.
- **Doctor-type recommendation** with urgency and fictional demo directory listings.
- **Appointment booking:** patients book a time with an approved AIRA doctor (directly, or from AIRA's doctor recommendation); doctors manage availability in My Calendar. Double bookings are prevented, emergencies are never turned into routine bookings, and nothing is booked without the patient's confirmation.
- **Doctor workspace:** for each appointment the doctor sees the reason for the visit and, where the patient consented, the linked AI consultation (labelled AI-generated), health record and reports; they write private clinical observations, an assessment and follow-up instructions, and complete the appointment. The patient then sees the assessment and follow-up, never the private observations.
- **Three portals:** patients (email verification with a 6-digit code), doctors (four-step registration with documents; clinical access and appointments only after admin approval) and administrators (applications, users, knowledge base, audit log, retention).

## Architecture and technologies

| Layer | Technology |
|---|---|
| Web interface | React 19, TypeScript, Vite, Tailwind CSS (patient, doctor and admin portals) |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, JWT, bcrypt |
| Database | PostgreSQL 14 (SQLite fallback) |
| Vector store | Qdrant, embedded (knowledge base and per-patient memory) |
| Language model | `qwen3:8b` via Ollama (schema-constrained JSON replies) |
| Embeddings | `nomic-embed-text` via Ollama |
| Speech-to-text | faster-whisper `small` (runs in the backend process) |
| Safety | Deterministic red-flag rules and an output guard; the final risk is never lower than the rules' risk |
| Tests | pytest (fake LLM), Playwright (Chromium) |

Each patient message goes through one pipeline (`backend/app/ai/pipeline.py`): safety pre-check → patient context → knowledge retrieval → one JSON call to the model → safety review → output cleaning → storage. See [ARCHITECTURE.md](ARCHITECTURE.md) and [AIRA_TECHNICAL_EXPLANATION.md](AIRA_TECHNICAL_EXPLANATION.md).

---

## 1. Prerequisites

Tested on macOS 26, Apple M1 Pro, 16 GB RAM.

| Requirement | Install |
|---|---|
| Python 3.11+ (3.12 tested) | `brew install python@3.12` |
| Node.js 20+ | `brew install node` |
| Ollama | `brew install ollama` |
| PostgreSQL 14 (optional; SQLite is used if it is not running) | `brew install postgresql@14 && brew services start postgresql@14` |

## Database setup and migrations

`start_aira.command` starts PostgreSQL (Homebrew service) and creates the `aira` database if needed; if PostgreSQL is not available it uses SQLite at `backend/storage/aira.db`. The schema is created and updated by Alembic migrations (`backend/migrations/versions/0001`–`0007`), applied automatically when the backend starts; demo data is loaded by `backend/scripts/seed_demo.py`. Readable SQL copies of the schema, migrations and seed data are in [database/](database/README.md).

**Upgrading an existing database (one time).** Migration `0007` adds the `appointment_slots` and `appointments` tables and changes no existing table. It runs automatically the first time AIRA starts from this version. For a database that holds data you want to keep, back it up first and apply the migration on its own:

```bash
pg_dump aira > ~/aira_backup_before_0007.sql
cd backend && ./.venv/bin/alembic upgrade head
```

To go back to a version without appointments, run `./.venv/bin/alembic downgrade 0006` (this deletes all appointment data) or restore the backup with `dropdb aira && createdb aira && psql aira < ~/aira_backup_before_0007.sql`.

## 2. Start AIRA

```bash
./start_aira.command
```

Or double-click `start_aira.command` in Finder. On every start the script checks the prerequisites; creates `backend/.venv` and `backend/.env` if they are missing; starts PostgreSQL and Ollama; pulls missing models; rebuilds the web interface when the source has changed; applies database migrations; loads the demo data; and opens http://localhost:8000.

## 3. Stop AIRA

Press **Ctrl+C** in the start window, or run:

```bash
./stop_aira.command
```

Ollama and PostgreSQL keep running as background services.

## 4. Portals and demo accounts

All demo accounts use the password `demo1234`. They are fictional and already verified.

| Portal | Sign-in page | Demo accounts |
|---|---|---|
| Patient | http://localhost:8000/login | `priya@aira.demo` (asthma, allergies, a lab report), `arjun@aira.demo` (new patient) |
| Doctor | http://localhost:8000/for-doctors/login | `doctor@aira.demo` (Dr. Meera Iyer, approved; open appointment times for the next 7 days), `dr.ravi@aira.demo` (pending review) |
| Administrator | http://localhost:8000/admin/login | `admin@aira.demo` |

A pending doctor sees only their application; clinical features are enforced in the backend for approved doctors only. Demonstration scenarios are in [AIRA_DEMO_GUIDE.md](AIRA_DEMO_GUIDE.md).

To restore the demo data, stop AIRA and run `cd backend && ./.venv/bin/python -m scripts.seed_demo --reset`.

## 5. Email verification codes

New accounts confirm their email with a 6-digit code. In the local setup, email is **not sent**: codes and doctor-application notifications appear in the `start_aira.command` window and in `logs/backend.log` (look for "AIRA EMAIL"). Codes are valid for 10 minutes; a new code can be requested after 60 seconds.

SMTP delivery is implemented but not configured. To test real email, set `AIRA_EMAIL_BACKEND=smtp` and the `AIRA_SMTP_*` settings in `backend/.env` (see [docs/ACCOUNTS_AND_VERIFICATION.md](docs/ACCOUNTS_AND_VERIFICATION.md)).

## 6. Tests

```bash
cd backend && ./.venv/bin/python -m pytest -q     # 198 backend tests, fake LLM, about 2 minutes
cd frontend && npm run build                       # type-check and build the web interface
cd frontend && npm run test:e2e                    # 23 browser journeys on an isolated instance (needs Ollama)
```

Run `cd frontend && npx playwright install chromium` once before the browser tests. The browser tests use a throwaway database under `frontend/e2e/.tmp/` and never touch your data. Details: [docs/TESTING.md](docs/TESTING.md).

## 7. Configuration and data locations

| What | Where |
|---|---|
| Local settings (secret key, database URL, models, email) | `backend/.env` (created from `backend/.env.example`; never committed) |
| All settings and defaults | `backend/app/config.py` (environment variables `AIRA_*`) |
| Database migrations | `backend/migrations/versions/` (applied at start-up); plain-SQL copies in `database/` |
| Knowledge base (34 documents) | `backend/app/rag/knowledge/` (embedded into Qdrant at start-up) |
| Vector store, uploaded reports, doctor documents | `backend/storage/` (local data; never committed) |
| Logs | `logs/backend.log`, `logs/seed.log`, `logs/frontend-build.log` |
| Developer mode (hot reload: backend :8000, frontend :5173) | `./dev.sh` |

## 8. Models and assets

| Asset | Size | How it is obtained |
|---|---|---|
| `qwen3:8b` (Ollama, 4-bit) | about 5 GB | Pulled by `start_aira.command` if missing (falls back to `Qwen/Qwen3-8B-GGUF` on Hugging Face) |
| `nomic-embed-text` (Ollama) | about 270 MB | Pulled by `start_aira.command` if missing |
| Whisper `small` | about 480 MB | Downloaded automatically the first time the backend starts (Hugging Face cache) |

The model is set by `AIRA_LLM_MODEL` in `backend/.env`. `qwen3:4b` is a faster, less accurate option for 8 GB Macs. After the first download, inference works offline.

The fine-tuned model `aira-med-qwen3:8b` was an experimental component: it was evaluated against the base model and is **not** used by the application. Method, data and results are in [finetune/README.md](finetune/README.md) and [finetune/results/](finetune/results/).

---

## Project structure

```
AIRA/
├── start_aira.command, stop_aira.command, dev.sh
├── README.md, ARCHITECTURE.md, AIRA_TECHNICAL_EXPLANATION.md
├── AIRA_FINAL_AUDIT.md        live test results, bugs found and fixed
├── AIRA_DEMO_GUIDE.md         demonstration scenarios
├── backend/
│   ├── app/                   FastAPI app: api/, ai/, rag/ (incl. knowledge/), safety/, services/, models/, schemas/, auth/
│   ├── migrations/            Alembic migrations
│   ├── scripts/               demo seed, SQL export, live evaluation scenarios
│   └── tests/                 pytest suite
├── frontend/                  React app (src/) and Playwright tests (e2e/)
├── database/                  SQL schema, migrations, seed and example queries
├── docs/                      API, database, accounts, testing, security, limitations; sample_reports/ (synthetic)
├── finetune/                  QLoRA scripts, configuration, evaluation prompts and results
└── report_source/figures/     figures used in the report
```

## Documentation

- [docs/API.md](docs/API.md): REST API (interactive version at http://localhost:8000/docs)
- [docs/DATABASE.md](docs/DATABASE.md) and [database/README.md](database/README.md): schema and migrations
- [docs/ACCOUNTS_AND_VERIFICATION.md](docs/ACCOUNTS_AND_VERIFICATION.md): accounts, email codes, SMTP, doctor credential review
- [docs/TESTING.md](docs/TESTING.md): automated and browser tests
- [docs/SECURITY_PRIVACY.md](docs/SECURITY_PRIVACY.md): implemented controls and what further deployment would require
- [docs/LIMITATIONS.md](docs/LIMITATIONS.md): known limitations
- [finetune/README.md](finetune/README.md): fine-tuning experiment

## Limitations

- Not clinically validated; the red-flag rules are not a validated triage system, and model output can be wrong.
- Medication dose restrictions are prompt-level instructions, not enforced in code.
- English and Hindi were tested; other languages were not.
- PDF reports only (no OCR); the knowledge base has not been clinically reviewed.
- Prototype-level security (for example, no encryption at rest); it runs on one laptop and has not been prepared for deployment elsewhere.
- Doctor approval is a manual administrator review, not an official medical-register check.

## Troubleshooting

| Problem | Fix |
|---|---|
| "AI engine offline, safety rules only" | `brew services start ollama`, then `ollama pull qwen3:8b` |
| Replies are very slow, or stop after the Mac slept | Plug in, turn off Low Power Mode, run `brew services restart ollama` |
| Port 8000 in use | The start script stops whatever is listening on its port. If another program uses 8000, start AIRA on another port: `AIRA_PORT=8080 ./start_aira.command` (and stop it with `AIRA_PORT=8080 ./stop_aira.command`) |
| "Qdrant storage is already accessed by another instance" | Only one backend can run at a time; stop the other instance |
| Microphone does nothing | Allow microphone access; voice needs `localhost`. Typing always works |
| A doctor sees only "my application" | Expected until an admin approves the application |
