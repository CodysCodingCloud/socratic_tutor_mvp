# Socratic Tutor

**An AI tutor that teaches instead of tells.**

Socratic Tutor is a computer science capstone prototype designed to help students practice mathematics through guided reasoning rather than simply receiving answers. Its primary educational focus is middle-school mathematics, organized around Common Core standards.

## Features

- Student registration, login, and grade selection.
- Curriculum-based mathematics problem selection.
- Conversational tutoring with guiding questions, feedback, and hints.
- Optional image uploads of student work.
- Saved conversations and the ability to revisit earlier practice.
- Student dashboard and learning statistics: problems practiced, problems solved, success rate, recent topic distribution, average turns per problem, and a monthly practice calendar.
- Light and dark themes.

## Architecture

```text
React / Vite frontend (port 5173)
              | HTTP / JSON
FastAPI backend (port 8000) ---- OpenAI-compatible model provider
              |                    structured tutor responses
          MongoDB 7.0
```

The frontend handles navigation, student interaction, and statistics presentation. The backend authenticates requests, retrieves curriculum questions, constructs tutor context, processes structured model responses, and persists conversation state. MongoDB stores accounts, sessions, conversations, and curriculum data. Docker Compose coordinates local services.

| Component | Technology |
| --- | --- |
| Frontend | React, Vite, React Router, CSS |
| Backend | Python, FastAPI, Pydantic, OpenAI SDK |
| Database | MongoDB 7.0, PyMongo |
| Mathematical utilities | SymPy and symbolic validation |
| Local environment | Docker Compose |

## Quick start

### Prerequisites

- Git and Docker Desktop (Windows/macOS), or Docker Engine with the Compose plugin (Linux).
- Access to this repository.
- An API key and an OpenAI-compatible provider supporting the configured tutor model for live tutoring. The default model identifier is defined by `TUTOR_MODEL` in `pybackend/server.py`; the provider must support it and structured responses.

Open a terminal at the repository root. Confirm Docker is running:

```sh
docker compose version
docker info
```

### Configure the environment

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

macOS/Linux:

```sh
cp .env.example .env
```

Only copy the template if `.env` does not already exist. Edit the local `.env` file privately. Follow the information in the existing .env.example for your local .env file configuration.

Never commit `.env` or publish credentials. Changing the MongoDB password in `.env` does not automatically update an existing database volume.

### Start the application for the first time

On Windows (PowerShell):

```powershell
.\start.ps1
```

On macOS/Linux:

```sh
bash start.sh
```

Alternatively, run the equivalent commands from the root:

```sh
docker compose build
docker compose up -d mongo
docker compose --profile setup run --rm seed
docker compose run --rm --no-deps frontend npm ci
docker compose up -d backend frontend
```

The seed service initializes a fresh database and preserves recognized initialized databases. It refuses a partially initialized database rather than automatically deleting it.

Open:

- Frontend: <http://localhost:5173>
- API documentation: <http://localhost:8000/docs>
- OpenAPI schema: <http://localhost:8000/openapi.json>

### Everyday development

```sh
docker compose up -d --build
docker compose ps
```

To stop the application while preserving data:

```sh
docker compose down
```

**Warning:** `docker compose down -v` deletes named volumes, including the local database. Do not use it for routine restarts. The legacy scripts under `data/` include destructive initialization operations and are not needed for ordinary startup.

## Student workflow

1. Register or log in.
2. Select a grade and curriculum topic, then choose a problem.
3. Work through the problem with the tutor. Explain reasoning, ask for help, or submit an image of written work.
4. Continue until the session is completed or reaches its turn limit.
5. Visit earlier conversations or open the statistics page to review progress.

## Tutoring approach

The tutor uses a system prompt and a structured `TutorTurn` response rather than fine-tuning a model. The application supplies context including the problem, reference answer, previous messages, and turn state. Structured fields distinguish attempted final answers, correctness, misconceptions, hints, readiness to move on, and student-facing feedback. The reviewed backend limits a conversation to 10 student turns and tracks up to 3 hints; this is not a guarantee of model compliance or mathematical accuracy.

The question-generation workflow and symbolic validation utilities are separate from the normal tutoring conversation. A mathematically verified reference answer does not establish that every tutor response is correct.

## Learning statistics

| Metric | Definition |
| --- | --- |
| Problems practiced | Conversations with at least one student turn |
| Problems solved | Conversations judged correct at least once by the tutor; older records use an approximate fallback |
| Success rate | Solved conversations divided by practiced conversations |
| Practice by topic | Distribution of the recent conversations by curriculum topic |
| Average turns | Mean student turns in the returned recent conversations |
| Practice calendar | Distinct latest-activity dates of the returned recent conversations |

The overall counts are historical, but topic, turn and calendar statistics use up to 20 recent conversations. They are not a complete login or practice history. Repeated questions may count as separate sessions. Conversations whose original questions no longer exist may contribute to overall counts without appearing in history. Synthetic demo data, if used, must be kept separate from actual evaluation data.

## API overview

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/register` | Register student |
| POST | `/login` | Authenticate student |
| GET | `/common_core` | Retrieve curriculum |
| POST | `/get_question_data` | Retrieve question data |
| POST | `/conversations` | Create a conversation with a question ID |
| GET | `/conversations` | List recent conversations |
| GET | `/fetch_conversation/{conversation_id}` | Retrieve a saved conversation |
| POST | `/send_message` | Submit a tutor turn |
| GET | `/stats` | Retrieve student performance counts |

Protected endpoints use an `Authorization: Bearer <token>` header. Login and registration return opaque session tokens, whose hashes and expiration are stored in MongoDB. In the reviewed version, sessions expire after seven days. Consult the live [Swagger UI](http://localhost:8000/docs) for current request and response schemas. See [API notes](docs/API.md) and the [Docker setup guide](DOCKER_SETUP_GUIDE.md); older examples may require updating to match the live implementation.

## Repository structure

```text
frontend/                  React application
  src/pages/               Screens, including dashboard and statistics
  src/components/          Shared navigation and route protection
  src/services/            API client functions
pybackend/                 FastAPI application
  agent/                   LLM request/response handling
  tutor_data_controller/   Database access, prompts and validation
  server.py                Application and tutoring orchestration
  main.py                  HTTP endpoints
  tutor_turn.py            Structured tutor response schema
data/                      Curriculum data and initialization utilities
docs/API.md                API documentation
compose.yaml               Local container configuration
start.ps1 / start.sh       Startup scripts
.env.example               Environment template
```

## Testing and troubleshooting

Run frontend checks from the root with the stack running:

```sh
docker compose exec frontend npm run lint
docker compose exec frontend npm run build
```

Backend test scripts are located in `pybackend/`; review their requirements before execution, especially scripts that call a model or write to a database. Use disposable test accounts and a test database for write tests.

Manual smoke test: register a fresh account, log in, select a problem, submit a turn, reopen the conversation, verify the dashboard and statistics, and switch between light and dark themes. Test an empty history, invalid credentials, a completed conversation, and provider failure handling. Verify that the practice calendar reflects the latest activity dates rather than login dates.

```sh
docker compose ps
docker compose logs --tail=100 backend
docker compose logs --tail=100 frontend
docker compose logs --tail=100 mongo
```

If the app cannot connect, verify Docker, the backend URL, database health, and provider configuration. If seeding reports a partially initialized database, investigate rather than resetting the volume. See [Docker setup guide](DOCKER_SETUP_GUIDE.md) for platform-specific help.

## Limitations and future work

- LLM responses may contain mathematical errors or misinterpret student reasoning.
- Correctness statistics are based on tutor judgments, not independent assessment.
- Calendar and topic statistics cover only recent available conversations; login streaks and personalized improvement recommendations are not implemented.
- The application is a local academic prototype, not a production-ready service. Production deployment requires a security and privacy review, HTTPS, appropriate secret management, and suitable handling of student data and model-provider requests.
- Future work may include historical analytics, stronger answer verification, broader evaluation with consented participants, and more robust question-history preservation.




