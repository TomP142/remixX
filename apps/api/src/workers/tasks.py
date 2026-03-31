"""Celery tasks for audio processing.

Tasks:
  - process_upload: chains analyse → separate → waveforms
  - run_remix: planning → execution → evaluation (with up to 3 iteration loop)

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
from src.models.project import Evaluation, Project, ProjectStatus, RemixPlan, Track, TrackType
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
# process_upload task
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


# ---------------------------------------------------------------------------
# run_remix task
# ---------------------------------------------------------------------------


@shared_task(bind=True, name="run_remix", max_retries=0)
def run_remix(self, project_id: str, prompt: str | None = None) -> dict:  # type: ignore[override]
    """AI remix pipeline: plan → execute → evaluate (up to 3 iterations).

    Args:
        project_id: UUID string of the Project row.
        prompt: User remix prompt; falls back to project.prompt if not provided.
    """
    from src.services import evaluation as eval_svc
    from src.services import remix_executor as executor
    from src.services import remix_planner as planner

    pid = UUID(project_id)
    session = _get_sync_session()

    try:
        project = session.get(Project, pid)
        if project is None:
            raise ValueError(f"Project {project_id} not found in DB")

        effective_prompt = prompt or project.prompt or "remix into something interesting"
        project_dir = _resolve_project_dir(project_id)
        stems_dir = project_dir / "stems"
        processed_dir = project_dir / "processed"
        generated_dir = project_dir / "generated"
        final_dir = project_dir / "final"
        waveforms_dir = project_dir / "waveforms"

        for d in (processed_dir, generated_dir, final_dir, waveforms_dir):
            d.mkdir(parents=True, exist_ok=True)

        # ------------------------------------------------------------------ #
        # Collect stems from the DB (iteration=0 tracks)
        # ------------------------------------------------------------------ #
        stem_tracks = _load_stem_tracks(session, pid)
        if not stem_tracks:
            raise ValueError(f"No stem tracks found for project {project_id}. Run upload first.")

        original_bpm = project.bpm or 120.0
        original_key = project.key

        # ------------------------------------------------------------------ #
        # Stage 1 — Planning
        # ------------------------------------------------------------------ #
        _publish_progress(project_id, "planning", 5, "Generating remix plan…")
        project.status = ProjectStatus.PLANNING
        session.add(project)
        session.commit()

        plan = planner.generate_plan(
            prompt=effective_prompt,
            original_bpm=original_bpm,
            original_key=original_key,
            time_signature=project.time_signature or "4/4",
        )
        target_bpm = float(plan.get("target_bpm", original_bpm))

        # Save initial plan
        iteration = 0
        db_plan = RemixPlan(
            project_id=pid,
            iteration=iteration,
            plan_json=plan,
        )
        session.add(db_plan)
        project.current_iteration = iteration
        session.add(project)
        session.commit()

        _publish_progress(
            project_id,
            "planning",
            100,
            f"Plan ready: {plan.get('genre', 'custom')} at {target_bpm:.0f} BPM",
        )

        # ------------------------------------------------------------------ #
        # Iteration loop (up to 3 attempts)
        # ------------------------------------------------------------------ #
        MAX_ITERATIONS = 3
        remix_path: Path | None = None
        evaluation_result = None

        for iteration in range(MAX_ITERATIONS):
            logger.info("Starting remix iteration %d for project %s", iteration, project_id)
            iter_progress_base = int(10 + iteration * 27)

            # -------------------------------------------------------------- #
            # Stage 2 — Execution
            # -------------------------------------------------------------- #
            _publish_progress(
                project_id,
                "remixing",
                iter_progress_base,
                f"Iteration {iteration + 1}: processing stems…",
            )
            project.status = ProjectStatus.REMIXING
            project.current_iteration = iteration
            session.add(project)
            session.commit()

            processed_iter_dir = processed_dir / f"iter_{iteration}"
            processed_iter_dir.mkdir(parents=True, exist_ok=True)

            # Process each stem
            processed_stem_paths: dict[str, Path] = {}
            stem_configs = plan.get("per_stem_transforms", {})

            for stem_idx, (stem_name, stem_path) in enumerate(stem_tracks.items()):
                stem_config = stem_configs.get(stem_name, {})
                _publish_progress(
                    project_id,
                    "remixing",
                    iter_progress_base + 2 + stem_idx * 2,
                    f"Processing {stem_name} stem…",
                )
                processed_path = executor.process_stem(
                    stem_name=stem_name,
                    stem_path=stem_path,
                    stem_config=stem_config,
                    original_bpm=original_bpm,
                    target_bpm=target_bpm,
                    output_dir=processed_iter_dir,
                )
                processed_stem_paths[stem_name] = processed_path

            # Generate new parts
            generated_iter_dir = generated_dir / f"iter_{iteration}"
            generated_iter_dir.mkdir(parents=True, exist_ok=True)
            generated_paths: list[dict] = []

            for part_idx, part_spec in enumerate(plan.get("generate_parts", [])):
                _publish_progress(
                    project_id,
                    "remixing",
                    iter_progress_base + 10 + part_idx * 3,
                    f"Generating {part_spec['name']}…",
                )
                part_output = generated_iter_dir / f"{part_spec['name']}.wav"
                melody_path: Path | None = None
                if part_spec.get("melody_conditioning_stem"):
                    cond_stem = part_spec["melody_conditioning_stem"]
                    melody_path = processed_stem_paths.get(cond_stem)

                executor.generate_audio(
                    prompt=part_spec["prompt"],
                    duration=float(part_spec.get("duration_seconds", 30.0)),
                    output_path=part_output,
                    melody_conditioning_path=melody_path,
                )
                generated_paths.append(
                    {"path": str(part_output), "volume_db": float(part_spec.get("volume_db", 0.0))}
                )

            # Mix everything together
            _publish_progress(project_id, "remixing", iter_progress_base + 18, "Mixing tracks…")
            mix_inputs = [
                {"path": str(p), "volume_db": float(stem_configs.get(n, {}).get("volume_db", 0.0))}
                for n, p in processed_stem_paths.items()
            ] + generated_paths

            remix_path = final_dir / f"remix_iter_{iteration}.wav"
            executor.mix_tracks(mix_inputs, remix_path)

            _publish_progress(
                project_id,
                "remixing",
                iter_progress_base + 22,
                f"Iteration {iteration + 1} mix ready",
            )

            # Persist Track records for this iteration's processed/generated stems
            _persist_remix_tracks(
                session=session,
                project_id=pid,
                iteration=iteration,
                processed_stems=processed_stem_paths,
                generated_parts=[(p["path"], part_spec)
                                  for p, part_spec in zip(generated_paths, plan.get("generate_parts", []))],
                waveforms_dir=waveforms_dir,
                duration_hint=target_bpm,
            )

            # -------------------------------------------------------------- #
            # Stage 3 — Evaluation
            # -------------------------------------------------------------- #
            _publish_progress(
                project_id,
                "evaluating",
                iter_progress_base + 24,
                f"Evaluating iteration {iteration + 1}…",
            )
            project.status = ProjectStatus.EVALUATING
            session.add(project)
            session.commit()

            evaluation_result = eval_svc.evaluate(
                remix_path=remix_path,
                iteration=iteration,
                plan=plan,
            )

            # Save Evaluation record
            db_eval = Evaluation(
                project_id=pid,
                iteration=iteration,
                objective_scores=evaluation_result.objective_scores,
                subjective_scores=evaluation_result.subjective_scores,
                feedback=evaluation_result.feedback or None,
                passed=evaluation_result.passed,
            )
            session.add(db_eval)
            session.commit()

            _publish_progress(
                project_id,
                "evaluating",
                iter_progress_base + 26,
                f"Iteration {iteration + 1} evaluation: {'passed' if evaluation_result.passed else 'needs improvement'}",
            )

            if evaluation_result.passed:
                logger.info(
                    "Remix passed evaluation at iteration %d for project %s",
                    iteration,
                    project_id,
                )
                break

            # If we have more iterations left, generate a delta plan
            if iteration < MAX_ITERATIONS - 1:
                _publish_progress(
                    project_id,
                    "planning",
                    iter_progress_base + 27,
                    f"Iteration {iteration + 1} needs work — refining plan…",
                )
                plan = planner.generate_delta_plan(
                    original_plan=plan,
                    evaluation_feedback=evaluation_result.feedback,
                    original_bpm=original_bpm,
                    original_key=original_key,
                )
                target_bpm = float(plan.get("target_bpm", original_bpm))
                db_plan = RemixPlan(
                    project_id=pid,
                    iteration=iteration + 1,
                    plan_json=plan,
                )
                session.add(db_plan)
                session.commit()

        # ------------------------------------------------------------------ #
        # Final waveform for the best remix
        # ------------------------------------------------------------------ #
        if remix_path and remix_path.exists():
            final_waveform_path = waveforms_dir / "remix_final.json"
            generate_waveform(remix_path, final_waveform_path)

            # Add a PROCESSED track record for the final mix
            from src.services.analysis import _analyze_mock  # noqa: PLC0415

            try:
                duration = _get_audio_duration(remix_path)
            except Exception:
                duration = None

            final_track = Track(
                project_id=pid,
                name="Final Mix",
                type=TrackType.PROCESSED,
                file_path=str(remix_path),
                waveform_path=str(final_waveform_path),
                duration=duration,
                iteration=project.current_iteration,
            )
            session.add(final_track)

        # ------------------------------------------------------------------ #
        # Mark project complete
        # ------------------------------------------------------------------ #
        project.status = ProjectStatus.COMPLETE
        session.add(project)
        session.commit()

        passed = evaluation_result.passed if evaluation_result else False
        _publish_progress(
            project_id,
            "complete",
            100,
            "Remix complete!" if passed else "Remix complete (best attempt saved)",
        )
        logger.info("run_remix complete for project %s", project_id)

        return {
            "project_id": project_id,
            "iterations": iteration + 1,
            "passed": passed,
            "remix_path": str(remix_path) if remix_path else None,
        }

    except Exception as exc:
        logger.error("run_remix failed for %s: %s", project_id, traceback.format_exc())
        _publish_progress(project_id, "failed", 0, f"Remix failed: {exc}")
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


# ---------------------------------------------------------------------------
# Internal helpers for run_remix
# ---------------------------------------------------------------------------


def _resolve_project_dir(project_id: str) -> Path:
    """Return the storage directory for a project."""
    storage_dir = Path(settings.STORAGE_DIR).resolve()
    return storage_dir / "projects" / project_id


def _load_stem_tracks(session: Session, project_id: UUID) -> dict[str, Path]:
    """Return a dict of stem_name -> Path for iteration-0 STEM tracks."""
    from sqlalchemy import select as sa_select

    rows = session.execute(
        sa_select(Track).where(
            Track.project_id == project_id,
            Track.type == TrackType.STEM,
            Track.iteration == 0,
        )
    ).scalars().all()

    stems: dict[str, Path] = {}
    for track in rows:
        path = Path(track.file_path)
        if path.exists():
            stems[track.name.lower()] = path
        else:
            logger.warning("Stem file missing: %s", path)
    return stems


def _persist_remix_tracks(
    session: Session,
    project_id: UUID,
    iteration: int,
    processed_stems: dict[str, Path],
    generated_parts: list[tuple[str, dict]],
    waveforms_dir: Path,
    duration_hint: float,
) -> None:
    """Create Track DB records for processed stems and generated parts."""
    for stem_name, stem_path in processed_stems.items():
        if not stem_path.exists():
            continue
        wf_path = waveforms_dir / f"{stem_name}_iter{iteration}.json"
        try:
            generate_waveform(stem_path, wf_path)
        except Exception as exc:
            logger.warning("Waveform generation failed for %s: %s", stem_path, exc)
            wf_path = None  # type: ignore[assignment]

        track = Track(
            project_id=project_id,
            name=f"{stem_name.capitalize()} (remix iter {iteration + 1})",
            type=TrackType.PROCESSED,
            file_path=str(stem_path),
            waveform_path=str(wf_path) if wf_path else None,
            duration=_get_audio_duration(stem_path),
            iteration=iteration,
        )
        session.add(track)

    for part_path_str, part_spec in generated_parts:
        part_path = Path(part_path_str)
        if not part_path.exists():
            continue
        wf_path = waveforms_dir / f"{part_spec['name']}_iter{iteration}.json"
        try:
            generate_waveform(part_path, wf_path)
        except Exception as exc:
            logger.warning("Waveform generation failed for %s: %s", part_path, exc)
            wf_path = None  # type: ignore[assignment]

        track = Track(
            project_id=project_id,
            name=f"{part_spec['name'].replace('_', ' ').title()} (iter {iteration + 1})",
            type=TrackType.GENERATED,
            file_path=str(part_path),
            waveform_path=str(wf_path) if wf_path else None,
            duration=float(part_spec.get("duration_seconds", 30.0)),
            volume_db=float(part_spec.get("volume_db", 0.0)),
            iteration=iteration,
        )
        session.add(track)

    session.commit()


def _get_audio_duration(audio_path: Path) -> float | None:
    """Return audio duration in seconds, or None on failure."""
    try:
        if SOUNDFILE_AVAILABLE_TASKS:
            import soundfile as sf  # type: ignore[import]

            info = sf.info(str(audio_path))
            return float(info.duration)
    except Exception:
        pass
    return None


# Lazy check for soundfile availability in this module
try:
    import soundfile as _sf  # type: ignore[import]  # noqa: F401

    SOUNDFILE_AVAILABLE_TASKS = True
except ImportError:
    SOUNDFILE_AVAILABLE_TASKS = False
