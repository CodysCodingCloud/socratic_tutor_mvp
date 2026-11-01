#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo 'Created .env; set OPENAI_API_KEY for live AI responses.'
fi
docker compose build
docker compose up -d mongo
docker compose --profile setup run --rm seed
docker compose run --rm --no-deps frontend npm ci
docker compose up -d backend frontend
echo 'Frontend: http://localhost:5173 | API: http://localhost:8000/docs'
