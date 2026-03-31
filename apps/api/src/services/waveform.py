"""Waveform peak generation service.

Produces a JSON file containing an array of peak amplitude values (normalised
-1.0 to 1.0) for use in the frontend waveform visualiser.

Real mode: reads actual audio samples via soundfile.
Mock mode: generates random peaks so the UI can render without audio deps.
"""

from __future__ import annotations

import json
import logging
import math
import random
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Graceful imports
# ---------------------------------------------------------------------------
try:
    import numpy as np
    import soundfile as sf

    SOUNDFILE_AVAILABLE = True
except ImportError:
    SOUNDFILE_AVAILABLE = False
    logger.warning("soundfile/numpy not installed — waveform service running in MOCK mode")

MOCK_MODE: bool = not SOUNDFILE_AVAILABLE

DEFAULT_NUM_PEAKS: int = 1800  # ~30 s at 60 fps, or zoom-friendly count


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_waveform(
    audio_path: str | Path,
    output_path: str | Path,
    num_peaks: int = DEFAULT_NUM_PEAKS,
) -> Path:
    """Generate a waveform peaks JSON file from `audio_path`.

    The JSON contains a single key ``"peaks"`` with a list of floats in
    [-1, 1].  The output file is written to `output_path` and its path is
    returned.
    """
    audio_path = Path(audio_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    if not MOCK_MODE:
        peaks = _peaks_real(audio_path, num_peaks)
    else:
        peaks = _peaks_mock(audio_path, num_peaks)

    payload = {"peaks": peaks, "num_peaks": len(peaks), "source": str(audio_path.name)}
    output_path.write_text(json.dumps(payload), encoding="utf-8")
    logger.debug("Waveform JSON written to %s (%d peaks)", output_path, len(peaks))
    return output_path


# ---------------------------------------------------------------------------
# Real peak extraction
# ---------------------------------------------------------------------------


def _peaks_real(audio_path: Path, num_peaks: int) -> list[float]:
    """Downsample audio to `num_peaks` RMS values per channel (mono mix)."""
    data, _ = sf.read(str(audio_path), dtype="float32", always_2d=True)
    # Mix to mono
    mono = data.mean(axis=1)

    n_samples = len(mono)
    if n_samples == 0:
        return [0.0] * num_peaks

    chunk_size = max(1, n_samples // num_peaks)
    peaks: list[float] = []
    for i in range(0, n_samples, chunk_size):
        chunk = mono[i : i + chunk_size]
        rms = float(np.sqrt(np.mean(chunk**2)))
        peaks.append(round(min(rms, 1.0), 4))
        if len(peaks) >= num_peaks:
            break

    # Pad if needed (very short files)
    while len(peaks) < num_peaks:
        peaks.append(0.0)

    return peaks


# ---------------------------------------------------------------------------
# Mock peak generation
# ---------------------------------------------------------------------------


def _peaks_mock(audio_path: Path, num_peaks: int) -> list[float]:
    """Generate realistic-looking waveform peaks using the filename as seed."""
    rng = random.Random(audio_path.name)
    peaks: list[float] = []

    # Simulate dynamic sections: quiet intro, loud verse/chorus pattern
    section_length = num_peaks // 8
    amplitude = 0.1
    for i in range(num_peaks):
        # Gradually raise/lower amplitude in sections
        if i % section_length == 0:
            amplitude = rng.uniform(0.1, 0.85)
        noise = rng.gauss(0, 0.05)
        # Add slight sine-wave envelope for realism
        envelope = amplitude * (0.7 + 0.3 * math.sin(i * 2 * math.pi / section_length))
        value = round(max(-1.0, min(1.0, envelope + noise)), 4)
        peaks.append(value)

    return peaks
