from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.database import get_session
from src.core.storage import save_upload
from src.models.project import Evaluation, Project, RemixPlan
from src.models.schemas import (
    EvaluationRead,
    ProjectRead,
    RemixPlanRead,
    RemixRequest,
)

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


@router.post("/{project_id}/remix", status_code=status.HTTP_202_ACCEPTED)
async def start_remix(
    project_id: UUID,
    body: RemixRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Trigger the AI remix pipeline for a project.

    The pipeline runs asynchronously in a Celery worker. Use the WebSocket
    endpoint to receive real-time progress updates.
    """
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    from src.workers.tasks import run_remix  # noqa: PLC0415

    task = run_remix.delay(str(project_id), body.prompt)

    return {"task_id": task.id, "message": "Remix started"}


@router.get("/{project_id}/remix-plan", response_model=RemixPlanRead)
async def get_remix_plan(
    project_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> RemixPlanRead:
    """Return the latest remix plan for a project."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    result = await session.exec(
        select(RemixPlan)
        .where(RemixPlan.project_id == project_id)
        .order_by(RemixPlan.iteration.desc())
    )
    plan = result.first()
    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No remix plan found for this project",
        )
    return RemixPlanRead.model_validate(plan)


@router.get("/{project_id}/evaluations", response_model=list[EvaluationRead])
async def list_evaluations(
    project_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[EvaluationRead]:
    """Return all evaluations for a project, ordered by iteration."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    result = await session.exec(
        select(Evaluation)
        .where(Evaluation.project_id == project_id)
        .order_by(Evaluation.iteration.asc())
    )
    evals = result.all()
    return [EvaluationRead.model_validate(e) for e in evals]
