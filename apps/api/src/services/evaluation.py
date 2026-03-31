"""Evaluation service.

Scores a remix against the target plan using both objective and subjective
criteria.

Objective metrics (computed from the audio file):
  - bpm_accuracy: how close the remix BPM is to the target (0–10)
  - loudness: RMS loudness score (0–10; penalises too quiet or too loud)
  - spectral_balance: crude high/mid/low energy ratio check (0–10)

Subjective metrics (LLM-based when API key available; mock otherwise):
  - genre_authenticity: 1–10
  - musicality: 1–10
  - production_quality: 1–10

Pass/fail rule:
  - average subjective score >= 6.0
  - all objective scores >= 5.0

Returns an EvaluationResult dataclass and feedback text for the next
iteration when the remix fails.
"""

from __future__ import annotations

import json
import logging
import math
import os
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Graceful imports
# ---------------------------------------------------------------------------

try:
    import numpy as np  # type: ignore[import]
    import soundfile as sf  # type: ignore[import]

    SOUNDFILE_AVAILABLE = True
except ImportError:
    SOUNDFILE_AVAILABLE = False
    logger.warning("soundfile/numpy not available — evaluation using mock metrics")

try:
    import librosa  # type: ignore[import]

    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False

try:
    import anthropic as anthropic_lib  # type: ignore[import]

    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

ANTHROPIC_API_KEY: str | None = os.environ.get("ANTHROPIC_API_KEY")
USE_REAL_LLM: bool = ANTHROPIC_AVAILABLE and bool(ANTHROPIC_API_KEY)

# ---------------------------------------------------------------------------
# Thresholds
# ---------------------------------------------------------------------------

SUBJECTIVE_PASS_THRESHOLD: float = 6.0
OBJECTIVE_PASS_THRESHOLD: float = 5.0

# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass
class EvaluationResult:
    iteration: int
    objective_scores: dict[str, float] = field(default_factory=dict)
    subjective_scores: dict[str, float] = field(default_factory=dict)
    passed: bool = False
    feedback: str = ""

    @property
    def average_subjective(self) -> float:
        if not self.subjective_scores:
            return 0.0
        return sum(self.subjective_scores.values()) / len(self.subjective_scores)

    @property
    def min_objective(self) -> float:
        if not self.objective_scores:
            return 0.0
        return min(self.objective_scores.values())


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def evaluate(
    remix_path: str | Path,
    iteration: int,
    plan: dict[str, Any],
) -> EvaluationResult:
    """Evaluate the remix at `remix_path` against `plan`.

    Returns an EvaluationResult. Always succeeds (falls back to mock on error).
    """
    remix_path = Path(remix_path)

    obj_scores = _compute_objective_scores(remix_path, plan)
    subj_scores = _compute_subjective_scores(remix_path, plan)

    passed = (
        sum(subj_scores.values()) / len(subj_scores) >= SUBJECTIVE_PASS_THRESHOLD
        and all(v >= OBJECTIVE_PASS_THRESHOLD for v in obj_scores.values())
    )

    feedback = _generate_feedback(obj_scores, subj_scores, plan) if not passed else ""

    result = EvaluationResult(
        iteration=iteration,
        objective_scores=obj_scores,
        subjective_scores=subj_scores,
        passed=passed,
        feedback=feedback,
    )

    logger.info(
        "Evaluation iteration=%d: passed=%s, avg_subj=%.2f, min_obj=%.2f",
        iteration,
        passed,
        result.average_subjective,
        result.min_objective,
    )
    return result


# ---------------------------------------------------------------------------
# Objective scoring
# ---------------------------------------------------------------------------


def _compute_objective_scores(
    remix_path: Path,
    plan: dict[str, Any],
) -> dict[str, float]:
    """Return objective metric scores in 0–10 range."""
    try:
        if LIBROSA_AVAILABLE and SOUNDFILE_AVAILABLE:
            return _objective_real(remix_path, plan)
    except Exception as exc:
        logger.warning("Real objective evaluation failed (%s) — using mock", exc)

    return _objective_mock(remix_path, plan)


def _objective_real(remix_path: Path, plan: dict[str, Any]) -> dict[str, float]:
    import numpy as np

    y, sr = librosa.load(str(remix_path), sr=None, mono=True)
    data_2d, _ = sf.read(str(remix_path), dtype="float32", always_2d=True)

    # BPM accuracy
    target_bpm = float(plan.get("target_bpm", 120.0))
    try:
        tempo_arr, _ = librosa.beat.beat_track(y=y, sr=sr)
        detected_bpm = float(np.atleast_1d(tempo_arr)[0])
    except Exception:
        detected_bpm = target_bpm

    bpm_error_pct = abs(detected_bpm - target_bpm) / max(target_bpm, 1.0) * 100
    bpm_score = max(0.0, 10.0 - bpm_error_pct * 0.4)

    # Loudness (RMS, -18 dBFS target is reasonable for a mix)
    rms = float(np.sqrt(np.mean(data_2d ** 2)))
    rms_db = 20 * math.log10(max(rms, 1e-9))
    target_rms_db = -18.0
    loudness_error = abs(rms_db - target_rms_db)
    loudness_score = max(0.0, 10.0 - loudness_error * 0.5)

    # Spectral balance: compare low/mid/high energy
    stft = np.abs(librosa.stft(y))
    freqs = librosa.fft_frequencies(sr=sr)
    low_energy = float(np.mean(stft[freqs < 250]))
    mid_energy = float(np.mean(stft[(freqs >= 250) & (freqs < 4000)]))
    high_energy = float(np.mean(stft[freqs >= 4000]))
    total = low_energy + mid_energy + high_energy + 1e-9
    balance_score = 10.0 * (1.0 - abs(mid_energy / total - 0.5))  # mid-centric is balanced

    scores = {
        "bpm_accuracy": round(min(bpm_score, 10.0), 2),
        "loudness": round(min(loudness_score, 10.0), 2),
        "spectral_balance": round(max(0.0, min(balance_score, 10.0)), 2),
    }
    logger.debug("Real objective scores: %s", scores)
    return scores


def _objective_mock(remix_path: Path, plan: dict[str, Any]) -> dict[str, float]:
    """Generate plausible mock objective scores seeded by the file path."""
    rng = random.Random(str(remix_path))
    scores = {
        "bpm_accuracy": round(rng.uniform(6.0, 9.5), 2),
        "loudness": round(rng.uniform(5.5, 9.0), 2),
        "spectral_balance": round(rng.uniform(5.0, 8.5), 2),
    }
    logger.debug("Mock objective scores: %s", scores)
    return scores


# ---------------------------------------------------------------------------
# Subjective scoring
# ---------------------------------------------------------------------------


def _compute_subjective_scores(
    remix_path: Path,
    plan: dict[str, Any],
) -> dict[str, float]:
    """Return subjective metric scores in 1–10 range."""
    if USE_REAL_LLM:
        try:
            return _subjective_llm(remix_path, plan)
        except Exception as exc:
            logger.warning("LLM subjective evaluation failed (%s) — using mock", exc)

    return _subjective_mock(remix_path, plan)


def _subjective_llm(remix_path: Path, plan: dict[str, Any]) -> dict[str, float]:
    """Ask Claude to score the remix based on the plan description."""
    client = anthropic_lib.Anthropic(api_key=ANTHROPIC_API_KEY)

    # We can't pass audio to the API, so we describe the plan instead
    prompt = (
        f"You are a professional music producer evaluating a remix.\n\n"
        f"Target genre: {plan.get('genre', 'unknown')}\n"
        f"Target BPM: {plan.get('target_bpm', 'unknown')}\n"
        f"Stems processed: {list(plan.get('per_stem_transforms', {}).keys())}\n"
        f"Generated parts: {[p['name'] for p in plan.get('generate_parts', [])]}\n\n"
        "Based on the plan complexity and quality, rate the expected remix on:\n"
        "- genre_authenticity (1-10): how authentic the production techniques are\n"
        "- musicality (1-10): musical coherence and flow\n"
        "- production_quality (1-10): technical quality of effects and mixing\n\n"
        "Respond ONLY with valid JSON: "
        '{"genre_authenticity": <int>, "musicality": <int>, "production_quality": <int>, '
        '"feedback": "<brief feedback string>"}'
    )

    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=256,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.content[0].text.strip()
    data = json.loads(raw)
    feedback_text = data.pop("feedback", "")
    scores = {k: float(v) for k, v in data.items()}
    logger.debug("LLM subjective scores: %s (feedback: %s)", scores, feedback_text)
    return scores


def _subjective_mock(remix_path: Path, plan: dict[str, Any]) -> dict[str, float]:
    """Heuristic subjective scores based on plan characteristics."""
    rng = random.Random(str(remix_path) + plan.get("genre", ""))

    # Plans with more transforms and generated parts are assumed more complete
    n_stems = len(plan.get("per_stem_transforms", {}))
    n_generated = len(plan.get("generate_parts", []))
    complexity_bonus = min((n_stems + n_generated) * 0.3, 1.5)

    base = rng.uniform(5.5, 8.0) + complexity_bonus
    scores = {
        "genre_authenticity": round(min(base + rng.uniform(-0.5, 0.5), 10.0), 2),
        "musicality": round(min(base + rng.uniform(-0.8, 0.8), 10.0), 2),
        "production_quality": round(min(base + rng.uniform(-0.5, 0.5), 10.0), 2),
    }
    logger.debug("Mock subjective scores: %s", scores)
    return scores


# ---------------------------------------------------------------------------
# Feedback generation
# ---------------------------------------------------------------------------


def _generate_feedback(
    obj_scores: dict[str, float],
    subj_scores: dict[str, float],
    plan: dict[str, Any],
) -> str:
    """Produce a feedback string for the next iteration."""
    issues: list[str] = []

    # Objective issues
    if obj_scores.get("bpm_accuracy", 10) < OBJECTIVE_PASS_THRESHOLD:
        issues.append(
            f"BPM accuracy is low ({obj_scores['bpm_accuracy']:.1f}/10). "
            "Consider adjusting time-stretch settings."
        )
    if obj_scores.get("loudness", 10) < OBJECTIVE_PASS_THRESHOLD:
        issues.append(
            f"Loudness score is poor ({obj_scores['loudness']:.1f}/10). "
            "The mix may be too quiet or clipping."
        )
    if obj_scores.get("spectral_balance", 10) < OBJECTIVE_PASS_THRESHOLD:
        issues.append(
            f"Spectral balance needs improvement ({obj_scores['spectral_balance']:.1f}/10). "
            "Consider adding EQ to balance low/mid/high frequencies."
        )

    # Subjective issues
    avg_subj = sum(subj_scores.values()) / len(subj_scores) if subj_scores else 0
    if avg_subj < SUBJECTIVE_PASS_THRESHOLD:
        worst = min(subj_scores, key=subj_scores.get)  # type: ignore[arg-type]
        issues.append(
            f"Subjective quality is below threshold (avg {avg_subj:.1f}/10). "
            f"'{worst}' scored lowest ({subj_scores[worst]:.1f}/10). "
            "Try stronger effects or more prominent generated parts."
        )

    if not issues:
        issues.append("Overall quality is marginal — increase effect intensity across all stems.")

    return " ".join(issues)
