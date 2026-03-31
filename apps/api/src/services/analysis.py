"""Audio analysis service.

Extracts BPM, key, time signature, and song structure (sections with timestamps)
from an audio file.

Real mode: uses librosa when available.
Mock mode (default): returns realistic fake data so the pipeline can be tested
without heavy ML dependencies installed.
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Try to import librosa; fall back to mock mode gracefully.
# ---------------------------------------------------------------------------
try:
    import librosa  # type: ignore[import]

    LIBROSA_AVAILABLE = True
    logger.info("librosa is available — using real audio analysis")
except ImportError:
    LIBROSA_AVAILABLE = False
    logger.warning("librosa not installed — analysis service running in MOCK mode")

MOCK_MODE: bool = not LIBROSA_AVAILABLE


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class Section:
    label: str  # e.g. "intro", "verse", "chorus", "bridge", "outro"
    start: float  # seconds
    end: float  # seconds


@dataclass
class AnalysisResult:
    bpm: float
    key: str  # e.g. "C major", "A minor"
    time_signature: str  # e.g. "4/4"
    duration: float  # seconds
    sections: list[Section] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_KEYS = [
    "C major", "C minor", "C# major", "C# minor",
    "D major", "D minor", "Eb major", "Eb minor",
    "E major", "E minor", "F major", "F minor",
    "F# major", "F# minor", "G major", "G minor",
    "Ab major", "Ab minor", "A major", "A minor",
    "Bb major", "Bb minor", "B major", "B minor",
]

_TIME_SIGS = ["4/4", "3/4", "6/8"]

_SECTION_TEMPLATES = [
    ["intro", "verse", "chorus", "verse", "chorus", "bridge", "chorus", "outro"],
    ["intro", "verse", "pre-chorus", "chorus", "verse", "pre-chorus", "chorus", "outro"],
    ["intro", "verse", "chorus", "verse", "chorus", "outro"],
]


def _mock_sections(duration: float) -> list[Section]:
    """Generate plausible song sections covering `duration` seconds."""
    labels = random.choice(_SECTION_TEMPLATES)
    # Distribute duration roughly across sections with some variation
    weights = [random.uniform(0.5, 1.5) for _ in labels]
    total_w = sum(weights)
    durations = [w / total_w * duration for w in weights]

    sections: list[Section] = []
    t = 0.0
    for label, dur in zip(labels, durations):
        sections.append(Section(label=label, start=round(t, 2), end=round(t + dur, 2)))
        t += dur
    return sections


def _real_key(y: "librosa.core.audio._AudioArray", sr: int) -> str:  # type: ignore[name-defined]
    """Estimate musical key using chromagram and a simple correlation approach."""
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
    chroma_mean = chroma.mean(axis=1)

    # Krumhansl-Schmuckler key profiles (major / minor)
    major_profile = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
    minor_profile = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]

    note_names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

    best_score = -float("inf")
    best_key = "C major"
    for i in range(12):
        rotated_major = major_profile[i:] + major_profile[:i]
        rotated_minor = minor_profile[i:] + minor_profile[:i]
        # Pearson-like correlation (simplified)
        score_major = sum(a * b for a, b in zip(chroma_mean.tolist(), rotated_major))
        score_minor = sum(a * b for a, b in zip(chroma_mean.tolist(), rotated_minor))
        if score_major > best_score:
            best_score = score_major
            best_key = f"{note_names[i]} major"
        if score_minor > best_score:
            best_score = score_minor
            best_key = f"{note_names[i]} minor"

    return best_key


def _real_sections(y: "librosa.core.audio._AudioArray", sr: int, duration: float) -> list[Section]:  # type: ignore[name-defined]
    """Segment audio into structural sections using librosa's recurrence matrix."""
    try:
        import numpy as np

        # Use beat-synchronous chroma features for segmentation
        tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
        chroma_sync = librosa.feature.chroma_cqt(y=y, sr=sr)
        chroma_sync = librosa.util.sync(chroma_sync, beat_frames, aggregate=np.median)

        # Build recurrence matrix and detect segment boundaries
        R = librosa.segment.recurrence_matrix(chroma_sync, width=3, mode="affinity", sym=True)
        df = librosa.segment.timelag_filter(librosa.segment.recurrence_to_lag(R))
        novelty = librosa.segment.path_enhance(df, n=15).diagonal()

        # Pick top-k boundary frames
        n_segments = min(8, max(3, int(duration / 30)))
        boundary_frames = librosa.util.localmax(novelty)
        boundary_times_all = librosa.frames_to_time(
            [i for i, v in enumerate(boundary_frames) if v], sr=sr
        )
        # Subsample to n_segments
        if len(boundary_times_all) > n_segments:
            step = len(boundary_times_all) // n_segments
            boundary_times = boundary_times_all[::step][:n_segments]
        else:
            boundary_times = boundary_times_all

        boundaries = [0.0] + list(boundary_times) + [duration]
        boundaries = sorted(set(round(float(b), 2) for b in boundaries))

        labels = ["intro", "verse", "pre-chorus", "chorus", "bridge", "outro"]
        sections = []
        for idx, (start, end) in enumerate(zip(boundaries[:-1], boundaries[1:])):
            label = labels[idx % len(labels)]
            sections.append(Section(label=label, start=start, end=end))
        return sections

    except Exception as exc:
        logger.warning("Section detection failed (%s), falling back to mock sections", exc)
        return _mock_sections(duration)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def analyze(file_path: str | Path) -> AnalysisResult:
    """Analyse an audio file and return an AnalysisResult.

    Uses librosa when available; otherwise returns plausible mock data
    derived from the file so the downstream pipeline works end-to-end.
    """
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Audio file not found: {file_path}")

    if not MOCK_MODE:
        return _analyze_real(file_path)
    return _analyze_mock(file_path)


def _analyze_real(file_path: Path) -> AnalysisResult:
    logger.info("Analysing (real) %s", file_path)
    y, sr = librosa.load(str(file_path), sr=None, mono=True)
    duration = float(librosa.get_duration(y=y, sr=sr))

    # BPM — newer librosa returns an ndarray for tempo
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    import numpy as np
    bpm = round(float(np.atleast_1d(tempo)[0]), 2)

    # Key
    key = _real_key(y, sr)

    # Time signature — simple heuristic: count beats per measure
    # librosa doesn't detect time sig natively; default to 4/4
    time_signature = "4/4"

    sections = _real_sections(y, sr, duration)
    return AnalysisResult(
        bpm=bpm,
        key=key,
        time_signature=time_signature,
        duration=duration,
        sections=sections,
    )


def _analyze_mock(file_path: Path) -> AnalysisResult:
    """Return deterministic-ish mock data based on the file's size."""
    logger.info("Analysing (mock) %s", file_path)
    rng = random.Random(file_path.stat().st_size)

    bpm = round(rng.uniform(80, 180), 1)
    key = rng.choice(_KEYS)
    time_signature = rng.choice(_TIME_SIGS)

    # Estimate duration from file size (very rough: ~10 bytes/ms for compressed audio)
    size_bytes = file_path.stat().st_size
    duration = round(size_bytes / 10_000, 1)  # rough seconds
    duration = max(30.0, min(duration, 300.0))

    sections = _mock_sections(duration)
    return AnalysisResult(
        bpm=bpm,
        key=key,
        time_signature=time_signature,
        duration=duration,
        sections=sections,
    )
