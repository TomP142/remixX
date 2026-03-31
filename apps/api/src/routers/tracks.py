"""Track endpoints.

  GET  /api/projects/{project_id}/tracks          — list all tracks
  GET  /api/projects/{project_id}/tracks/{tid}/audio    — stream audio file
  GET  /api/projects/{project_id}/tracks/{tid}/waveform — return waveform peaks JSON
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse, JSONResponse
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.database import get_session
from src.models.project import Project, Track
from src.models.schemas import TrackRead

router = APIRouter(prefix="/api/projects", tags=["tracks"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _get_project_or_404(project_id: UUID, session: AsyncSession) -> Project:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


async def _get_track_or_404(
    project_id: UUID, track_id: UUID, session: AsyncSession
) -> Track:
    result = await session.exec(
        select(Track).where(Track.id == track_id, Track.project_id == project_id)
    )
    track = result.first()
    if track is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")
    return track


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/{project_id}/tracks", response_model=list[TrackRead])
async def list_tracks(
    project_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[TrackRead]:
    """Return all tracks belonging to a project."""
    await _get_project_or_404(project_id, session)
    result = await session.exec(
        select(Track).where(Track.project_id == project_id).order_by(Track.name)
    )
    return [TrackRead.model_validate(t) for t in result.all()]


@router.get("/{project_id}/tracks/{track_id}/audio")
async def stream_audio(
    project_id: UUID,
    track_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> FileResponse:
    """Stream the audio file for a track with proper content-type and Range support."""
    await _get_project_or_404(project_id, session)
    track = await _get_track_or_404(project_id, track_id, session)

    audio_path = Path(track.file_path)
    if not audio_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio file not found on disk",
        )

    mime_type, _ = mimetypes.guess_type(str(audio_path))
    if mime_type is None:
        # Default based on common audio extensions
        suffix = audio_path.suffix.lower()
        mime_type = {
            ".wav": "audio/wav",
            ".mp3": "audio/mpeg",
            ".ogg": "audio/ogg",
            ".flac": "audio/flac",
            ".m4a": "audio/mp4",
            ".aac": "audio/aac",
        }.get(suffix, "application/octet-stream")

    return FileResponse(
        path=str(audio_path),
        media_type=mime_type,
        filename=audio_path.name,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Disposition": f'inline; filename="{audio_path.name}"',
        },
    )


@router.get("/{project_id}/tracks/{track_id}/waveform")
async def get_waveform(
    project_id: UUID,
    track_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> JSONResponse:
    """Return the pre-computed waveform peaks JSON for a track."""
    await _get_project_or_404(project_id, session)
    track = await _get_track_or_404(project_id, track_id, session)

    if not track.waveform_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Waveform data not yet available for this track",
        )

    waveform_path = Path(track.waveform_path)
    if not waveform_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Waveform file not found on disk",
        )

    import json  # noqa: PLC0415

    try:
        payload = json.loads(waveform_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to read waveform data: {exc}",
        ) from exc

    return JSONResponse(content=payload)
