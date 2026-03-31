---
name: new-service
description: Scaffold a new Python service module in the backend following project conventions
user-invocable: true
allowed-tools: "Read, Write, Glob"
argument-hint: "<service_name>"
---

# Create New Backend Service

Create a new service at `apps/api/src/services/$ARGUMENTS[0].py`.

## Template

```python
"""$ARGUMENTS[0] service for remixX."""

from __future__ import annotations

import logging
from pathlib import Path

from src.config import settings
from src.core.storage import get_project_path

logger = logging.getLogger(__name__)


def process(project_id: str) -> None:
    """Main entry point for this service.

    Args:
        project_id: UUID of the project to process.
    """
    project_path = get_project_path(project_id)
    logger.info("Starting %s for project %s", "$ARGUMENTS[0]", project_id)

    # TODO: implement

    logger.info("Completed %s for project %s", "$ARGUMENTS[0]", project_id)
```

## Conventions

- Stateless functions (no classes unless managing resources like GPU models)
- Accept `project_id` or file paths as input
- Use `pathlib.Path` for file operations
- Use the storage abstraction from `core/storage.py`
- Log at INFO level for start/complete, DEBUG for details
- Type hints on all signatures
- Publish progress to Redis pub/sub when appropriate
