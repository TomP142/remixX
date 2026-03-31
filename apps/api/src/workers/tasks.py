"""Celery tasks for audio processing.

The main entry point is `process_upload`, which chains:
  1. Analyse the uploaded audio (BPM, key, structure)
  2. Separate into 4 stems (vocals/drums/bass/other)
  3. Generate waveform peak JSON for each stem + the original

Progress events are published to Redis pub/sub so the WebSocket router can
forward them to connected browser clients.
"""

from __future__ import annotations

import json
import logging
import traceback
from pathlib import Path
from uuid import UUID

import redis as redis_lib
from celery import shared_task
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.core.config import settings
from src.models.project import Project, ProjectStatus, Track, TrackType
from src.services.analysis import analyze
from src.services.separation import separate
from src.services.waveform import generate_waveform

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sync database helpers (Celery tasks are synchronous)
# ---------------------------------------------------------------------------

_sync_url = settings.DATABASE_URL.replace("+asyncpg", "+psycopg2")
_sync_engine = create_engine(_sync_url, pool_pre_ping=True)
_SyncSession = sessionmaker(bind=_sync_engine, expire_on_commit=False)


def _get_sync_session() -> Session:
    return _SyncSession()


# ---------------------------------------------------------------------------
# Redis pub/sub helper
# ---------------------------------------------------------------------------

_redis_client: redis_lib.Redis | None = None


def _get_redis() -> redis_lib.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis_lib.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_client


def _publish_progress(
    project_id: str | UUID,
    stage: str,
    progress: int,
    message: str,
) -> None:
    """Publish a progress event to `project:{project_id}:progress`."""
    channel = f"project:{project_id}:progress"
    payload = json.dumps({"stage": stage, "progress": progress, "message": message})
    try:
        _get_redis().publish(channel, payload)
    except Exception as exc:
        logger.warning("Failed to publish progress to Redis: %s", exc)


# ---------------------------------------------------------------------------
# Main task
# ---------------------------------------------------------------------------


@shared_task(bind=True, name="process_upload", max_retries=0)
def process_upload(self, project_id: str, file_path: str) -> dict:  # type: ignore[override]
    """Full processing pipeline: analyse → separate → waveforms.

    Args:
        project_id: UUID string of the Project row.
        file_path: Absolute path to the uploaded audio file.
    """
    pid = UUID(project_id)
    file_path_obj = Path(file_path)
    project_dir = file_path_obj.parent  # storage/projects/{id}/

    session = _get_sync_session()
    try:
        project = session.get(Project, pid)
        if project is None:
            raise ValueError(f"Project {project_id} not found in DB")

        # ------------------------------------------------------------------ #
        # Stage 1 — Analysis
        # ------------------------------------------------------------------ #
        _publish_progress(project_id, "analyzing", 5, "Starting audio analysis…")
        project.status = ProjectStatus.ANALYZING
        session.add(project)
        session.commit()

        _publish_progress(project_id, "analyzing", 20, "Extracting BPM and key…")
        result = analyze(file_path_obj)

        project.bpm = result.bpm
        project.key = result.key
        project.time_signature = result.time_signature
        session.add(project)
        session.commit()

        _publish_progress(project_id, "analyzing", 50, "Detecting song structure…")
        logger.info(
            "Analysis complete for %s: %.1f BPM, %s, %s",
            project_id,
            result.bpm,
            result.key,
            result.time_signature,
        )
        _publish_progress(project_id, "analyzing", 100, "Analysis complete")

        # ------------------------------------------------------------------ #
        # Stage 2 — Stem separation
        # ------------------------------------------------------------------ #
        _publish_progress(project_id, "separating", 5, "Starting stem separation…")
        project.status = ProjectStatus.SEPARATING
        session.add(project)
        session.commit()

        stems_dir = project_dir / "stems"
        stems_dir.mkdir(parents=True, exist_ok=True)

        _publish_progress(project_id, "separating", 20, "Separating vocals, drums, bass, other…")
        separation = separate(file_path_obj, stems_dir)
        _publish_progress(project_id, "separating", 80, "Stems separated successfully")

        # ------------------------------------------------------------------ #
        # Stage 3 — Waveform generation
        # ------------------------------------------------------------------ #
        _publish_progress(project_id, "separating", 85, "Generating waveform data…")

        waveforms_dir = project_dir / "waveforms"
        waveforms_dir.mkdir(parents=True, exist_ok=True)

        # Waveform for the original upload
        original_waveform_path = waveforms_dir / "original.json"
        generate_waveform(file_path_obj, original_waveform_path)

        # Waveform + Track record for each stem
        stem_tracks: list[Track] = []
        for idx, (stem_name, stem_path) in enumerate(separation.stems.items()):
            waveform_path = waveforms_dir / f"{stem_name}.json"
            generate_waveform(stem_path, waveform_path)

            track = Track(
                project_id=pid,
                name=stem_name.capitalize(),
                type=TrackType.STEM,
                file_path=str(stem_path),
                waveform_path=str(waveform_path),
                duration=result.duration,
                iteration=0,
            )
            session.add(track)
            stem_tracks.append(track)

            _publish_progress(
                project_id,
                "separating",
                85 + (idx + 1) * 3,
                f"Waveform for {stem_name} ready",
            )

        session.commit()
        _publish_progress(project_id, "separating", 100, "All stems ready")

        # ------------------------------------------------------------------ #
        # Mark complete
        # ------------------------------------------------------------------ #
        project.status = ProjectStatus.COMPLETE
        session.add(project)
        session.commit()

        _publish_progress(project_id, "complete", 100, "Processing complete!")
        logger.info("process_upload complete for project %s", project_id)

        return {
            "project_id": project_id,
            "bpm": result.bpm,
            "key": result.key,
            "stems": list(separation.stems.keys()),
        }

    except Exception as exc:
        logger.error("process_upload failed for %s: %s", project_id, traceback.format_exc())
        _publish_progress(project_id, "failed", 0, f"Processing failed: {exc}")
        try:
            project = session.get(Project, pid)
            if project:
                project.status = ProjectStatus.FAILED
                session.add(project)
                session.commit()
        except Exception:
            pass
        raise
    finally:
        session.close()
