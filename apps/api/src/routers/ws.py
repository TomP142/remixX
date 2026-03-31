"""WebSocket router for real-time project processing progress.

Clients connect to `/ws/{project_id}` and receive JSON messages published
by Celery tasks via Redis pub/sub channel `project:{project_id}:progress`.

Message format:
    {"stage": "analyzing", "progress": 50, "message": "Extracting BPM..."}
"""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from src.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/{project_id}")
async def project_progress(websocket: WebSocket, project_id: UUID) -> None:
    """Stream processing progress for a project to a WebSocket client."""
    await websocket.accept()
    logger.info("WebSocket connected for project %s", project_id)

    channel = f"project:{project_id}:progress"
    redis_client: aioredis.Redis = aioredis.from_url(
        settings.REDIS_URL, decode_responses=True
    )
    pubsub = redis_client.pubsub()

    try:
        await pubsub.subscribe(channel)
        logger.debug("Subscribed to Redis channel %s", channel)

        while True:
            # Poll Redis for a message with a short timeout so we can also
            # check if the WebSocket has been closed by the client.
            try:
                message = await asyncio.wait_for(
                    pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0),
                    timeout=2.0,
                )
            except asyncio.TimeoutError:
                # No message yet — send a keepalive ping and loop
                try:
                    await websocket.send_text('{"type":"ping"}')
                except Exception:
                    break
                continue

            if message is not None and message.get("type") == "message":
                data = message["data"]
                try:
                    await websocket.send_text(data)
                except Exception:
                    logger.debug("WebSocket send failed for project %s", project_id)
                    break

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected for project %s", project_id)
    except Exception as exc:
        logger.error("WebSocket error for project %s: %s", project_id, exc)
        try:
            await websocket.close(code=1011)
        except Exception:
            pass
    finally:
        try:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()
            await redis_client.aclose()
        except Exception:
            pass
        logger.info("WebSocket cleanup done for project %s", project_id)
