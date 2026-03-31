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
!`cd /Users/tomp/Development/remixX && docker compose up -d 2>&1 | tail -5`
```

2. Check if Docker services are healthy:
```bash
!`docker compose -f /Users/tomp/Development/remixX/docker-compose.yml ps --format "table {{.Name}}\t{{.Status}}" 2>&1`
```

Start the following services. Run each in the background and report their status:

1. **FastAPI backend** at http://localhost:8000:
   ```
   cd /Users/tomp/Development/remixX/apps/api && uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
   ```

2. **Celery worker**:
   ```
   cd /Users/tomp/Development/remixX/apps/api && celery -A src.workers.celery_app worker -Q analysis,separation,generation,evaluation -c 1
   ```

3. **Next.js frontend** at http://localhost:3000:
   ```
   cd /Users/tomp/Development/remixX/apps/web && npm run dev
   ```

Start each service in the background using Bash with `run_in_background`. Report which services started successfully and their URLs.
