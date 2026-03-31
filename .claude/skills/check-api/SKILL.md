---
name: check-api
description: Test backend API endpoints by making HTTP requests and verifying responses
user-invocable: true
allowed-tools: "Bash, Read"
argument-hint: "[endpoint]"
---

# Check API Endpoints

Test the remixX backend API at http://localhost:8000.

If `$ARGUMENTS` specifies an endpoint, test that specifically. Otherwise, run through all endpoints:

1. **Health check**: `GET /health` — expect 200
2. **List projects**: `GET /api/projects` — expect 200 with JSON array
3. **Create project**: `POST /api/projects` with a test MP3 — expect 201
4. **Get project**: `GET /api/projects/{id}` — expect 200 with project data
5. **Get tracks**: `GET /api/projects/{id}/tracks` — expect 200 with track array
6. **WebSocket**: Connect to `ws://localhost:8000/ws/{project_id}` — expect connection success

Use `curl` for REST endpoints. Report status codes and response shapes. Flag any errors.
