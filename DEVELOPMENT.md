# Development Guide

Environment-specific setup for **Windows 10 + WSL2 + InstaBox Free** using the
`agent-browser` template, **OpenCode**, and **Docker Engine** inside the InstaBox
cloud machine.

## Machine constraints (InstaBox Free)

- 4 vCPU, 8 GiB RAM (about 4.2 GiB typically available), 20 GiB persistent disk.
- The machine **auto-pauses after 30 minutes idle**; persistent files on `/data`
  survive pause/resume/stop/start.
- Only `/data` is persistent. **Docker's root dir (`/var/lib/docker`) is on the
  root disk and is NOT persistent** across machine stop/start, so all durable
  application data is bind-mounted under `/data/cti-platform/data`.

## Accessing the machine

1. Open the InstaBox dashboard and connect to the machine (web shell or the
   Computer tab).
2. The project lives at `/data/cti-platform`.

```bash
cd /data/cti-platform
```

## Launching OpenCode

OpenCode is the selected coding agent.
```bash
cd /data/cti-platform
opencode --version     # confirm installed
opencode               # start in the project directory
```

The OpenCode model/provider is configured in `opencode.json` (the coding agent's
own credentials). This is independent of the CTI application's AI configuration
and is never used by the application containers.

## Starting and stopping the stack

```bash
cd /data/cti-platform

# Start everything (builds if needed, runs migrations)
docker compose up -d --build

# Stop (containers removed; data persists in ./data)
docker compose down

# Stop and remove images too
docker compose down --rmi local
```

On first start, ensure `backend/.env` exists:

```bash
cp backend/.env.example backend/.env
```

## Inspecting containers and logs

```bash
docker compose ps                       # status + health
docker compose logs -f backend          # follow backend logs
docker compose logs -f worker           # follow worker logs
docker stats                            # live resource usage
```

## Running migrations

Migrations run automatically on backend/worker start. To run manually:

```bash
docker compose run --rm --no-deps backend alembic upgrade head
```

## Running backend tests

Tests use an in-memory SQLite database and run on the host with the project
virtualenv:

```bash
cd /data/cti-platform/backend
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

## Building the frontend

```bash
cd /data/cti-platform/frontend
npm install
npm run build      # production build (also verified in CI-style checks)
```

## Accessing the application from Windows

Expose the **frontend only** through InstaBox's supported **public-port**
feature:

- Frontend → port `3000` (this is the only port you need to publish)

Then open the published frontend URL in your Windows browser. All API calls go
through the same-origin Next.js proxy route (`/api/backend/*`), which forwards
them to the backend over the internal Docker network (`http://backend:8000`). The
backend (8000), PostgreSQL (5432), and Redis (6379) stay internal to the Docker
network and are intentionally **not** published. You do **not** need to expose
the backend publicly, and no `NEXT_PUBLIC_API_URL` or backend token is required
by the browser.

## Recovering after an automatic pause

1. Resume/reconnect the machine via InstaBox.
2. Check the previous OpenCode session is still available; if not, inspect Git
   status and running services.
3. Restart the stack if needed:

   ```bash
   cd /data/cti-platform
   docker compose up -d
   ```

4. Verify health:

   ```bash
   docker compose ps
   curl -s http://localhost:8000/health
   ```

Do not blindly repeat operations that may already have completed — migrations are
idempotent and the outbox is safe to re-drain.

## Preserving application data

All durable data lives under `/data/cti-platform/data`:

| Path | Contents |
|---|---|
| `data/postgres` | PostgreSQL data files |
| `data/redis` | Redis persistence |
| `data/storage` | Generated documents and uploads |
| `data/beat` | Celery beat scheduler state |

These are bind-mounted from the persistent disk and survive machine lifecycle
operations. Because Docker images/containers are on the non-persistent root disk,
they are rebuilt on `docker compose up --build` after a machine restart — this is
expected and safe.

## Resource-aware configuration

Compose sets conservative limits per service (see `deploy.resources`). Total
memory is well under the machine budget, leaving room for the OS, Docker, and
OpenCode. A single Celery worker with concurrency 2 is used initially.

## Security practices in development

- Never hardcode credentials or API keys; use environment variables.
- `backend/.env` and `.env` are local-only and must not be committed.
- Treat all collected external content as untrusted.

## Advisory synchronization (Milestone 4)

Synchronization is triggered through the API and executed by Celery:

- **CISA KEV:** `POST /api/v1/advisory-sync/cisa-kev` — scheduled daily via beat
  (`schedule-advisory-sync`, hourly scheduler picks due connectors).
- **NVD:** `POST /api/v1/advisory-sync/nvd` with an explicit `start`/`end`
  (window ≤ 7 days) — bounded; never a full-history foreground import.

Both persist a sync run and its transactional outbox event atomically, then the
outbox dispatcher enqueues the Celery task. Sync requests return 202 immediately.

Checkpoints are persisted in PostgreSQL (`advisory_sync_checkpoints`), so a bounded
NVD sync can resume after an InstaBox pause without re-fetching processed pages.
Schedules are UTC and use limited jitter; at most one overdue run per connector is
created after resume (no unlimited catch-up). **Schedules do not execute while the
InstaBox machine is paused.**

The optional NVD API key is server-side only (`NVD_API_KEY` in the backend
environment); it is never exposed to the frontend or committed.
