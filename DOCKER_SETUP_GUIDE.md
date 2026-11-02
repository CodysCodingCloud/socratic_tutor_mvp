# Socratic Tutor — Docker Setup and Ongoing Development

**Project:** React + Vite frontend, FastAPI backend, MongoDB 7.0; managed by the **root-level `compose.yaml`**.

Suggested repository location: `docs/DOCKER_SETUP_GUIDE.md`. The commands below must be run from the **repository root**, not `data/`.

## 1. Folder structure

```text
socratic_tutor_mvp/
├── frontend/            # React / Vite
├── pybackend/           # FastAPI
├── data/                # MongoDB initialization and curriculum files
├── compose.yaml         # All three services + optional seed profile
├── .env.example         # Safe environment template
├── start.ps1            # Windows first-time startup
└── start.sh             # macOS / Linux first-time startup
```

Use `compose.yaml` at the project root. `data/docker-compose.yaml` is a legacy database-only Compose file; **do not run it alongside the main stack** or you may create a duplicate MongoDB container/port conflict.

## 2. Prerequisites (all platforms)

- **Git** installed.
- **Docker Desktop** (Windows/macOS) or **Docker Engine + Docker Compose plugin** (Linux), started and healthy.
- Enough disk space to download MongoDB, Node.js, and Python container images.
- Access to the team's GitHub repository.
- An OpenAI API key **only if testing live LLM responses**. Registration/UI/API checks do not inherently require a live LLM call.

Check your installation:

```bash
git --version
docker --version
docker compose version
docker info
```

`docker info` must succeed before trying to start the services. Docker Compose's `docker compose` syntax (space, not hyphen) is required.

## 3. First-time setup on Windows (PowerShell)

1. Start Docker Desktop.
2. Open PowerShell / VS Code terminal in your chosen parent folder and clone the repo:
   ```powershell
   git clone https://github.com/CodysCodingCloud/socratic_tutor_mvp.git
   cd socratic_tutor_mvp
   ```
3. Create your local `.env` (optional before running the script, since the script creates it when absent):
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` to choose a unique local `MONGO_ROOT_PASSWORD`, and set `OPENAI_API_KEY` **only if needed**. Never commit `.env`. If you changed `MONGO_HOST_PORT`, ensure that host port is free.
4. Review `start.ps1`, then run:
   ```powershell
   .\start.ps1
   ```
   If your execution policy prevents a **trusted, reviewed** downloaded script from running, try `Unblock-File .\start.ps1` when the policy permits; otherwise use the manual Compose commands in section 6. Avoid permanent or machine-wide policy changes.
5. Verify services and open the app:
   ```powershell
   docker compose ps
   ```
   - http://localhost:5173 — frontend
   - http://localhost:8000/docs — FastAPI interactive docs

## 4. First-time setup on macOS

1. Install/start Docker Desktop and install Git (e.g. via Xcode Command Line Tools or preferred package manager).
2. In Terminal:
   ```bash
   git clone https://github.com/CodysCodingCloud/socratic_tutor_mvp.git
   cd socratic_tutor_mvp
   cp .env.example .env
   ```
3. Edit `.env` locally to set your MongoDB root password, optionally `OPENAI_API_KEY`, and change `MONGO_HOST_PORT` if port 27018 is occupied.
4. Review and run the included script (invoking via `bash` doesn't require executable permission):
   ```bash
   bash start.sh
   docker compose ps
   ```
5. Open http://localhost:5173 and http://localhost:8000/docs.

## 5. First-time setup on Linux

1. Install Git, Docker Engine, and the **Compose plugin**; start the Docker service. Your Linux user needs permission to use Docker, or you must use a suitable administrative configuration. Access to the `docker` group grants elevated control of the host, so follow your distribution's security guidance.
2. In your terminal:
   ```bash
   git clone https://github.com/CodysCodingCloud/socratic_tutor_mvp.git
   cd socratic_tutor_mvp
   cp .env.example .env
   ```
3. Edit `.env` for unique local credentials and optional `OPENAI_API_KEY`; verify `MONGO_HOST_PORT` is free.
4. Review and run:
   ```bash
   bash start.sh
   docker compose ps
   ```
5. Open http://localhost:5173 and http://localhost:8000/docs.

**Windows + WSL:** Either run the Windows PowerShell setup with Docker Desktop running, or use `bash start.sh` inside WSL with Docker Desktop WSL integration enabled. Do not run both stacks simultaneously against the same host ports.

## 6. What the first-time startup scripts actually do

Both `start.ps1` and `start.sh` follow the project's current configuration:

```bash
docker compose build
docker compose up -d mongo
docker compose --profile setup run --rm seed
docker compose run --rm --no-deps frontend npm ci
docker compose up -d backend frontend
```

They also create `.env` from `.env.example` if needed. The `seed` service uses `data/seed_if_needed.py` to create collections/curriculum **only when it identifies a fresh database**; it preserves a recognized initialized database and refuses a partially initialized one. If seeding fails, inspect the error rather than deleting data. The supplied script doesn't prove that every curriculum record was imported: use application/database checks as well.

**Important:** MongoDB credentials are used to initialize a *new volume*. Changing the password in `.env` later **does not automatically change the root user of an already initialized database**.

## 7. Everyday development on Windows, macOS, or Linux

With your repository clean (or changes safely committed/stashed):

```bash
git status
git pull --rebase origin main
docker compose up -d --build
docker compose ps
```

That updates containers **without re-running the seed process**. `backend` and `frontend` mount source directories for development and are configured for reload. Source-file changes may reflect automatically, while changes to image dependencies, Dockerfiles, or build configuration usually need a rebuild.

If you're also making changes: stage selected work (`git add -p <path>`), check `git diff --cached`, commit, stash unfinished work if needed, pull/rebase, reapply stash, rebuild/test, then `git push origin main`. See `GIT_DOCKER_QUICK_REFERENCE.md` for the detailed order.

Stop services without erasing MongoDB data:

```bash
docker compose down
```

Restart the existing services without rebuilding:

```bash
docker compose up -d
```

## 8. Troubleshooting

| Symptom | First check / action |
| --- | --- |
| Docker daemon unavailable | Start Docker Desktop / Docker Engine; check `docker info` |
| Host port 27018 already allocated | `docker ps -a`; check for an old `tutor-mongo` container; change `MONGO_HOST_PORT` in `.env` if needed |
| Frontend not reflecting source edits | Check `docker compose logs -f frontend` and confirm you're editing `frontend/`; `docker compose restart frontend` |
| FastAPI returns 500 | Inspect `docker compose logs --tail=100 backend`; verify API/DB schema compatibility |
| Browser says `Failed to fetch` | Check backend status, API URL (`http://localhost:8000`), and browser Network tab |
| Seed fails because database is partially initialized | Preserve existing volume; investigate collections / seeding error; do not blindly reset |
| Teammates' changes cause Git conflict | `git status`, resolve conflicts, `git add` resolved files, `git rebase --continue` |
| `.env` accidentally staged | `git restore --staged .env` and add `.env` to `.gitignore`; rotate any exposed secrets |

For logs:

```bash
docker compose logs --tail=100 backend
docker compose logs --tail=100 frontend
docker compose logs --tail=100 mongo
```

**Data warning:** `docker compose down` retains MongoDB's named volume; `docker compose down -v` removes the project's named volumes and can permanently erase local MongoDB data. Do not use `-v` for normal development.

## 9. Checklist for a new teammate

- [ ] Git and Docker installed; Docker running
- [ ] Repository cloned and terminal opened at root
- [ ] `.env` created privately from `.env.example`
- [ ] Free MongoDB host port selected (default 27018)
- [ ] `start.ps1` (Windows) or `bash start.sh` (macOS/Linux) completed
- [ ] `docker compose ps` shows backend/frontend running and MongoDB healthy
- [ ] Frontend opens at http://localhost:5173
- [ ] FastAPI docs open at http://localhost:8000/docs
- [ ] At least one real API action checked (running containers alone isn't integration testing)
