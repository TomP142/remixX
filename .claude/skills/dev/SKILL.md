---
name: dev
description: Start all development services (Docker, API, frontend, Celery worker)
user-invocable: true
disable-model-invocation: true
allowed-tools: "Bash, Read"
---

# Start Development Environment

Start all remixX services for local development.

## Steps

1. Start Docker services (Redis + PostgreSQL):
```bash
!`docker compose up -d 2>&1 | tail -5`
```

2. Check if Docker services are healthy:
```bash
!`docker compose ps --format "table {{.Name}}\t{{.Status}}" 2>&1`
```

Start the following services. Run each in the background and report their status:

1. **FastAPI backend** at http://localhost:8000:
   ```
   cd apps/api && source .venv/Scripts/activate && uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
   ```

2. **Celery worker**:
   ```
   cd apps/api && source .venv/Scripts/activate && celery -A src.workers.celery_app worker -Q celery,analysis,separation,generation,evaluation -P solo
   ```

3. **Next.js frontend** at http://localhost:3000:
   ```
   cd apps/web && npm run dev
   ```

Start each service in the background using Bash with `run_in_background`. Report which services started successfully and their URLs.
