#!/usr/bin/env bash
# Lancement local sans Docker. Prérequis : Python 3.11+, Ollama installé (https://ollama.com).
set -e
cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
set -a; . ./.env; set +a
python -m venv .venv 2>/dev/null || true
. .venv/bin/activate
pip install -q -r requirements-dev.txt
if [ "$LLM_PROVIDER" = "ollama" ]; then
  ollama pull "$CHAT_MODEL" && ollama pull "$EMBED_MODEL"
fi
uvicorn app.main:app --reload --port 8000
