#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# Use Podman with: COMPOSE="podman compose" bash start.sh
COMPOSE_CMD="${COMPOSE:-docker compose}"
read -r -a COMPOSE_ARGS <<< "$COMPOSE_CMD"

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo 'Created .env; set OPENAI_MODEL and OPENAI_API_KEY before starting.'
fi

"${COMPOSE_ARGS[@]}" build
"${COMPOSE_ARGS[@]}" up -d mongo
"${COMPOSE_ARGS[@]}" --profile setup run --rm seed
"${COMPOSE_ARGS[@]}" run --rm --no-deps frontend npm ci
"${COMPOSE_ARGS[@]}" up -d backend frontend
echo 'Frontend: http://localhost:5173 | API: http://localhost:8000/docs'
