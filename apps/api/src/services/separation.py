"""Stem separation service.

Splits an audio file into 4 stems: vocals, drums, bass, other.

Real mode: uses Demucs (htdemucs model) when available.
Mock mode (default): copies the input file to each stem path, or generates
short silence files when soundfile is available, so the rest of the pipeline
can be exercised without GPU/ML dependencies.
"""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Graceful import of heavy dependencies
# ---------------------------------------------------------------------------
try:
    import demucs.api  # type: ignore[import]

    DEMUCS_AVAILABLE = True
    logger.info("Demucs is available — using real stem separation")
except ImportError:
    DEMUCS_AVAILABLE = False
    logger.warning("Demucs not installed — separation service running in MOCK mode")

try:
    import numpy as np
    import soundfile as sf

    SOUNDFILE_AVAILABLE = True
except ImportError:
    SOUNDFILE_AVAILABLE = False

MOCK_MODE: bool = not DEMUCS_AVAILABLE

STEM_NAMES: list[str] = ["vocals", "drums", "bass", "other"]


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass
class SeparationResult:
    stems: dict[str, Path]  # stem_name -> absolute path


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def separate(input_path: str | Path, output_dir: str | Path) -> SeparationResult:
    """Separate `input_path` into 4 stems, writing files under `output_dir`.

    Returns a SeparationResult with paths to each stem file (WAV).
    """
    input_path = Path(input_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if not MOCK_MODE:
        return _separate_real(input_path, output_dir)
    return _separate_mock(input_path, output_dir)


# ---------------------------------------------------------------------------
# Real separation (Demucs)
# ---------------------------------------------------------------------------


def _separate_real(input_path: Path, output_dir: Path) -> SeparationResult:
    logger.info("Separating (real/demucs) %s -> %s", input_path, output_dir)

    separator = demucs.api.Separator(model="htdemucs", device="cpu")
    _, separated = separator.separate_audio_file(str(input_path))

    stems: dict[str, Path] = {}
    for stem_name, tensor in separated.items():
        out_path = output_dir / f"{stem_name}.wav"
        demucs.api.save_audio(tensor, str(out_path), samplerate=separator.samplerate)
        stems[stem_name] = out_path
        logger.debug("Wrote stem %s -> %s", stem_name, out_path)

    return SeparationResult(stems=stems)


# ---------------------------------------------------------------------------
# Mock separation
# ---------------------------------------------------------------------------


def _separate_mock(input_path: Path, output_dir: Path) -> SeparationResult:
    """Copy the original file (or generate silence) into stem paths."""
    logger.info("Separating (mock) %s -> %s", input_path, output_dir)
    stems: dict[str, Path] = {}

    for stem_name in STEM_NAMES:
        out_path = output_dir / f"{stem_name}.wav"

        if SOUNDFILE_AVAILABLE:
            _write_silence_wav(out_path, duration_s=10.0, sr=44100)
        else:
            # Last resort: just copy the original file
            shutil.copy2(input_path, out_path)

        stems[stem_name] = out_path
        logger.debug("Mock stem %s -> %s", stem_name, out_path)

    return SeparationResult(stems=stems)


def _write_silence_wav(path: Path, duration_s: float, sr: int) -> None:
    """Write a silent WAV file of `duration_s` seconds at `sr` Hz."""
    n_samples = int(sr * duration_s)
    silence = np.zeros((n_samples, 2), dtype=np.float32)  # stereo
    sf.write(str(path), silence, sr, subtype="PCM_16")
