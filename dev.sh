#!/bin/zsh
# Developer mode: backend with auto-reload on :8000 + Vite dev server with hot reload on :5173.
ROOT="${0:A:h}"
cd "$ROOT/backend" && ./.venv/bin/uvicorn app.main:app --reload --port 8000 &
BACK=$!
trap 'kill $BACK 2>/dev/null' INT TERM EXIT
cd "$ROOT/frontend" && npm run dev
