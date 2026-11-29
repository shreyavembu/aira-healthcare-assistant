#!/bin/zsh
# Stops the AIRA backend (Ollama and PostgreSQL are left running as system services).
PORT="${AIRA_PORT:-8000}"
PIDS=$(lsof -ti tcp:$PORT 2>/dev/null)
if [[ -n "$PIDS" ]]; then
  echo "$PIDS" | xargs kill && echo "AIRA stopped."
else
  echo "AIRA is not running."
fi
