from pathlib import Path
from uuid import UUID

import aiofiles
from fastapi import UploadFile

from src.core.config import settings


def ensure_project_dir(project_id: UUID) -> Path:
    project_dir = Path(settings.STORAGE_DIR) / "projects" / str(project_id)
    project_dir.mkdir(parents=True, exist_ok=True)
    for subdir in ("stems", "iterations", "final", "waveforms"):
        (project_dir / subdir).mkdir(exist_ok=True)
    return project_dir


async def save_upload(project_id: UUID, file: UploadFile) -> Path:
    project_dir = ensure_project_dir(project_id)
    dest = project_dir / file.filename
    async with aiofiles.open(dest, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            await out.write(chunk)
    return dest
