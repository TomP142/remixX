from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.database import get_session
from src.core.storage import save_upload
from src.models.project import Project
from src.models.schemas import ProjectRead

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.post("/", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(
    file: UploadFile,
    name: str = Form(...),
    prompt: str | None = Form(None),
    session: AsyncSession = Depends(get_session),
) -> ProjectRead:
    project = Project(
        name=name,
        prompt=prompt,
        original_filename=file.filename or "upload",
    )
    session.add(project)
    await session.commit()
    await session.refresh(project)

    saved_path = await save_upload(project.id, file)

    # Fire the processing pipeline as a background Celery task (fire and forget).
    # Import here to avoid circular import at module load time.
    from src.workers.tasks import process_upload  # noqa: PLC0415

    process_upload.delay(str(project.id), str(saved_path))

    return ProjectRead.model_validate(project)


@router.get("/", response_model=list[ProjectRead])
async def list_projects(
    session: AsyncSession = Depends(get_session),
) -> list[ProjectRead]:
    result = await session.exec(select(Project).order_by(Project.created_at.desc()))
    projects = result.all()
    return [ProjectRead.model_validate(p) for p in projects]


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(
    project_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> ProjectRead:
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return ProjectRead.model_validate(project)
