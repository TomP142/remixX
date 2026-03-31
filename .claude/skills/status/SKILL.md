---
name: status
description: Show current project status - running services, recent changes, and phase progress
user-invocable: true
allowed-tools: "Bash, Read, Glob"
---

# Project Status

Check the current state of the remixX project.

## Services

Check if dev services are running:
```bash
!`docker compose -f /Users/tomp/Development/remixX/docker-compose.yml ps --format "table {{.Name}}\t{{.Status}}" 2>/dev/null || echo "Docker Compose: not running"`
```
```bash
!`curl -s -o /dev/null -w "API (localhost:8000): %{http_code}" http://localhost:8000/health 2>/dev/null || echo "API (localhost:8000): not running"`
```
```bash
!`curl -s -o /dev/null -w "Frontend (localhost:3000): %{http_code}" http://localhost:3000 2>/dev/null || echo "Frontend (localhost:3000): not running"`
```

## Recent Changes

```bash
!`cd /Users/tomp/Development/remixX && git log --oneline -10 2>/dev/null || echo "No git history yet"`
```

## File Counts

Report a summary of what exists:
- How many components in `apps/web/src/components/`
- How many services in `apps/api/src/services/`
- How many routers in `apps/api/src/routers/`
- How many Celery tasks defined

Cross-reference against the plan phases to indicate overall progress.
