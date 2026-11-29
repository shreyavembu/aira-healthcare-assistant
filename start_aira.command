#!/bin/zsh
# ============================================================================
#  AIRA — AI Interactive Medical Assistant
#  One-click local startup for macOS. Double-click this file in Finder, or run:
#      ./start_aira.command
#  Press Ctrl+C in this window to stop AIRA.
# ============================================================================
set -u
ROOT="${0:A:h}"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
LOGS="$ROOT/logs"
PORT="${AIRA_PORT:-8000}"
URL="http://localhost:$PORT"
mkdir -p "$LOGS"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

bold() { print -P "%B$1%b"; }
ok()   { print -P "  %F{green}✔%f $1"; }
warn() { print -P "  %F{yellow}!%f $1"; }
fail() { print -P "  %F{red}✘%f $1"; }

clear
bold "AIRA — AI Interactive Medical Assistant"
echo "Academic prototype · not a medical device"
echo

# ---------- prerequisites ----------
bold "1/6 Checking prerequisites"
PY=""
for c in python3.12 python3.13 python3.11 python3; do
  if command -v $c >/dev/null && $c -c 'import sys; exit(0 if sys.version_info >= (3,11) else 1)' 2>/dev/null; then PY=$(command -v $c); break; fi
done
[[ -z "$PY" ]] && { fail "Python 3.11+ not found. Install with: brew install python@3.12"; read -k1 "?Press any key to exit"; exit 1; }
ok "Python: $($PY --version)"
command -v npm >/dev/null || { fail "Node.js not found. Install with: brew install node"; read -k1 "?Press any key to exit"; exit 1; }
ok "Node: $(node --version)"

# ---------- backend environment ----------
bold "2/6 Preparing backend"
if [[ ! -x "$BACKEND/.venv/bin/python" ]]; then
  echo "  Creating Python virtual environment (first run only)…"
  "$PY" -m venv "$BACKEND/.venv" && "$BACKEND/.venv/bin/pip" install -q --upgrade pip
fi
if ! "$BACKEND/.venv/bin/python" -c "import fastapi, qdrant_client, faster_whisper" 2>/dev/null; then
  echo "  Installing Python dependencies (first run only, a few minutes)…"
  "$BACKEND/.venv/bin/pip" install -q -r "$BACKEND/requirements.lock.txt" || { fail "pip install failed"; exit 1; }  # pinned, tested versions
fi
if [[ ! -f "$BACKEND/.env" ]]; then
  cp "$BACKEND/.env.example" "$BACKEND/.env"
  SECRET=$("$BACKEND/.venv/bin/python" -c "import secrets; print(secrets.token_urlsafe(48))")
  sed -i '' "s|^AIRA_SECRET_KEY=.*|AIRA_SECRET_KEY=$SECRET|" "$BACKEND/.env"
  ok "Created backend/.env with a new secret key"
fi
ok "Backend ready"

# ---------- database ----------
bold "3/6 Database"
if command -v pg_isready >/dev/null && ! pg_isready -q 2>/dev/null; then
  PGSVC=$(brew services list 2>/dev/null | awk '/^postgresql/{print $1; exit}')
  [[ -n "$PGSVC" ]] && { echo "  Starting $PGSVC…"; brew services start "$PGSVC" >/dev/null 2>&1; sleep 3; }
fi
if command -v pg_isready >/dev/null && pg_isready -q 2>/dev/null; then
  psql -lqt 2>/dev/null | cut -d'|' -f1 | grep -qw aira || createdb aira 2>/dev/null
  ok "PostgreSQL is running (database: aira)"
else
  export AIRA_DATABASE_URL="sqlite:///$BACKEND/storage/aira.db"
  warn "PostgreSQL not available — using SQLite fallback ($AIRA_DATABASE_URL)"
fi

# ---------- local AI (Ollama) ----------
bold "4/6 Local AI engine (Ollama)"
MODEL=$(grep -E '^AIRA_LLM_MODEL=' "$BACKEND/.env" | cut -d= -f2-); MODEL=${MODEL:-qwen3:8b}
EMBED=$(grep -E '^AIRA_EMBEDDING_MODEL=' "$BACKEND/.env" | cut -d= -f2-); EMBED=${EMBED:-nomic-embed-text}
if ! command -v ollama >/dev/null; then
  warn "Ollama is not installed. Install with: brew install ollama   (AIRA will run with safety rules only)"
else
  if ! curl -s -m 2 localhost:11434/api/version >/dev/null; then
    echo "  Starting Ollama…"
    brew services start ollama >/dev/null 2>&1 || (ollama serve > "$LOGS/ollama.log" 2>&1 &)
    for i in {1..20}; do curl -s -m 1 localhost:11434/api/version >/dev/null && break; sleep 1; done
  fi
  if curl -s -m 2 localhost:11434/api/version >/dev/null; then
    ok "Ollama is running"
    has_model() {
      curl -s -m 10 localhost:11434/api/tags | "$PY" -c "import json,sys; names={m['name'] for m in json.load(sys.stdin).get('models',[])}; sys.exit(0 if sys.argv[1] in names or sys.argv[1]+':latest' in names else 1)" "$1" 2>/dev/null
    }
    for m in "$EMBED" "$MODEL"; do
      if has_model "$m"; then
        ok "Model available: $m"
      else
        warn "Downloading model $m (first run only — this can take a while)…"
        if ! ollama pull "$m" && [[ "$m" == "qwen3:8b" ]]; then
          # Fallback: the same pretrained Qwen3-8B weights published on Hugging Face
          warn "Ollama registry unreachable — trying Hugging Face mirror (Qwen/Qwen3-8B-GGUF)…"
          ollama pull hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M && ollama cp hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M qwen3:8b
        fi
        has_model "$m" && ok "Model available: $m" || warn "Could not download $m. AIRA will start, but AI replies need this model."
      fi
    done
  else
    warn "Ollama did not start — AIRA will run with safety rules only"
  fi
fi

# ---------- frontend ----------
bold "5/6 Building the web interface"
[[ -d "$FRONTEND/node_modules" ]] || (cd "$FRONTEND" && npm install --silent)
NEWEST_SRC=$(find "$FRONTEND/src" "$FRONTEND/index.html" -type f -newer "$FRONTEND/dist/index.html" 2>/dev/null | head -1)
if [[ ! -f "$FRONTEND/dist/index.html" || -n "$NEWEST_SRC" ]]; then
  (cd "$FRONTEND" && npm run build > "$LOGS/frontend-build.log" 2>&1) && ok "Web interface built" || { fail "Frontend build failed — see logs/frontend-build.log"; exit 1; }
else
  ok "Web interface up to date"
fi

# ---------- start ----------
bold "6/6 Starting AIRA"
if lsof -ti tcp:$PORT >/dev/null 2>&1; then
  warn "Port $PORT is in use — stopping the previous AIRA instance"
  lsof -ti tcp:$PORT | xargs kill 2>/dev/null; sleep 2
fi
cd "$BACKEND"
./.venv/bin/python -m scripts.seed_demo >> "$LOGS/seed.log" 2>&1 && ok "Demo data ready"
./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port $PORT > "$LOGS/backend.log" 2>&1 &
BACKEND_PID=$!
TAIL_PID=""
trap 'echo; echo "Stopping AIRA…"; kill $BACKEND_PID $TAIL_PID 2>/dev/null; exit 0' INT TERM
for i in {1..60}; do curl -s -m 1 "$URL/api/health" >/dev/null && break; sleep 1; done
if ! curl -s -m 2 "$URL/api/health" >/dev/null; then
  fail "Backend did not start — see logs/backend.log"; tail -20 "$LOGS/backend.log"; exit 1
fi
ok "AIRA is running at $URL"
echo
echo "  Demo logins (password: demo1234):"
echo "    patients  (sign in at /login):             priya@aira.demo (asthma history) · arjun@aira.demo (new)"
echo "    doctors   (sign in at /for-doctors/login): doctor@aira.demo (approved) · dr.ravi@aira.demo (pending review)"
echo "    admin     (sign in at /admin/login):       admin@aira.demo"
echo
echo "  Logs: $LOGS/backend.log"
echo "  Press Ctrl+C to stop AIRA."
# Development email: show verification codes and doctor notifications right here (they are not really sent).
EMAIL_BACKEND=$(grep -E '^AIRA_EMAIL_BACKEND=' "$BACKEND/.env" 2>/dev/null | cut -d= -f2-)
if [[ "${EMAIL_BACKEND:-console}" != "smtp" ]]; then
  echo
  bold "Development email"
  echo "  Emails (6-digit verification codes, doctor application updates) are NOT sent; they appear below."
  echo "  To send real email, set AIRA_EMAIL_BACKEND=smtp and the SMTP settings in backend/.env (see docs/ACCOUNTS_AND_VERIFICATION.md)."
  tail -n0 -F "$LOGS/backend.log" 2>/dev/null | awk '/AIRA EMAIL/{show=1} show{print; fflush()} show && /^=+$/{show=0; print ""}' &
  TAIL_PID=$!
fi
[[ -z "${AIRA_NO_BROWSER:-}" ]] && open "$URL"
wait $BACKEND_PID
[[ -n "$TAIL_PID" ]] && kill $TAIL_PID 2>/dev/null  # backend stopped (e.g. stop_aira.command): stop the email display too
pkill -f "tail -n0 -F $LOGS/backend.log" 2>/dev/null
