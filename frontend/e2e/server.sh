#!/bin/zsh
# Starts an ISOLATED AIRA instance for the browser end-to-end tests (never touches the real database):
#   - fresh SQLite database, vector store and file storage under frontend/e2e/.tmp
#   - demo accounts seeded (scripts/seed_demo.py)
#   - emails written to the log (console email backend): tests read the 6-digit codes from e2e/.tmp/backend.log
#   - the production frontend build (frontend/dist) served by the backend on one port
# Uses the real local Ollama models from backend/.env, so AI consultations are real.
set -e
HERE="${0:A:h}"
ROOT="${HERE:h:h}"
TMP="$HERE/.tmp"
rm -rf "$TMP" && mkdir -p "$TMP"

export AIRA_DATABASE_URL="sqlite:///$TMP/e2e.db"
export AIRA_QDRANT_PATH="$TMP/qdrant"
export AIRA_UPLOAD_DIR="$TMP/uploads"
export AIRA_DOCTOR_DOCUMENT_DIR="$TMP/doctor_documents"
export AIRA_SECRET_KEY="e2e-only-secret-key-not-used-anywhere-else-0123456789"
export AIRA_EMAIL_BACKEND="console"
export AIRA_OTP_RESEND_COOLDOWN_SECONDS="${AIRA_OTP_RESEND_COOLDOWN_SECONDS:-60}"

cd "$ROOT/backend"
./.venv/bin/python -m scripts.seed_demo > "$TMP/seed.log" 2>&1
exec ./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "${E2E_PORT:-8765}" > "$TMP/backend.log" 2>&1
