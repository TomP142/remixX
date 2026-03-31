---
name: new-endpoint
description: Scaffold a new FastAPI endpoint/router following project conventions
user-invocable: true
allowed-tools: "Read, Write, Glob"
argument-hint: "<router_name>"
---

# Create New API Router

Create or add to a router at `apps/api/src/routers/$ARGUMENTS[0].py`.

## Template for new router

```python
"""$ARGUMENTS[0] API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from src.core.db import get_session
from src.models.schemas import (
    # TODO: import request/response models
)

router = APIRouter(prefix="/api/$ARGUMENTS[0]", tags=["$ARGUMENTS[0]"])


@router.get("/")
async def list_items(session: Session = Depends(get_session)):
    """List all items."""
    # TODO: implement
    return []
```

## Conventions

- Router prefix: `/api/{resource_name}`
- Use `tags` for OpenAPI grouping
- Thin routers — business logic goes in `services/`
- Pydantic models from `models/schemas.py` for request/response
- DB session via `Depends(get_session)`
- Proper HTTP status codes (201 create, 404 not found, 422 validation)
- Register new routers in `main.py`: `app.include_router(router)`
