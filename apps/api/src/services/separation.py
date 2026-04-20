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

import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Graceful import of heavy dependencies
# ---------------------------------------------------------------------------
try:
    import torch  # type: ignore[import]
    from demucs.apply import apply_model  # type: ignore[import]
    from demucs.pretrained import get_model  # type: ignore[import]

    DEMUCS_AVAILABLE = True
    logger.info("Demucs is available — using real stem separation")
except ImportError:
    DEMUCS_AVAILABLE = False
    logger.warning("Demucs not installed — separation service running in MOCK mode")

try:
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

    model = get_model("htdemucs")
    model.eval()

    # Load audio via librosa (works on Windows without FFmpeg system install)
    import librosa
    audio_np, sr = librosa.load(str(input_path), sr=model.samplerate, mono=False)
    if audio_np.ndim == 1:
        audio_np = np.stack([audio_np, audio_np])  # mono -> stereo
    if audio_np.shape[0] != model.audio_channels:
        audio_np = audio_np[:model.audio_channels]
    wav = torch.from_numpy(audio_np).float()

    with torch.no_grad():
        sources = apply_model(model, wav[None], device="cpu")[0]

    # Save stems with soundfile (avoids torchaudio/torchcodec FFmpeg dependency)
    stems: dict[str, Path] = {}
    for idx, stem_name in enumerate(model.sources):
        out_path = output_dir / f"{stem_name}.wav"
        stem_np = sources[idx].cpu().numpy()  # shape: (channels, samples)
        sf.write(str(out_path), stem_np.T, model.samplerate)  # soundfile expects (samples, channels)
        stems[stem_name] = out_path
        logger.info("Wrote stem %s -> %s", stem_name, out_path)

    return SeparationResult(stems=stems)


# ---------------------------------------------------------------------------
# Mock separation
# ---------------------------------------------------------------------------


def _separate_mock(input_path: Path, output_dir: Path) -> SeparationResult:
    """Create pseudo-stems by frequency-band splitting the original audio.

    Without Demucs we can't do real source separation, but we can split
    the audio into frequency bands so each "stem" contains audible content
    and the DAW playback actually produces sound.
    """
    logger.info("Separating (mock/frequency-split) %s -> %s", input_path, output_dir)
    stems: dict[str, Path] = {}

    if SOUNDFILE_AVAILABLE:
        try:
            from scipy.signal import butter, sosfilt  # type: ignore[import]

            data, sr = sf.read(str(input_path), dtype="float32", always_2d=True)

            # Define frequency bands for each pseudo-stem
            # bass: 0-250 Hz, drums: 250-2000 Hz, vocals: 2000-8000 Hz, other: 8000+ Hz
            bands: dict[str, tuple[str, list[float]]] = {
                "bass": ("lowpass", [250]),
                "drums": ("bandpass", [250, 2000]),
                "vocals": ("bandpass", [2000, 8000]),
                "other": ("highpass", [8000]),
            }

            nyq = sr / 2.0
            for stem_name in STEM_NAMES:
                out_path = output_dir / f"{stem_name}.wav"
                btype, freqs = bands[stem_name]

                # Normalise frequencies to Nyquist
                norm_freqs = [min(f / nyq, 0.99) for f in freqs]
                # butter expects a scalar for lowpass/highpass, list for bandpass
                if len(norm_freqs) == 1:
                    norm_freqs = norm_freqs[0]

                try:
                    sos = butter(4, norm_freqs, btype=btype, output="sos")
                    # Filter each channel
                    filtered = np.column_stack([
                        sosfilt(sos, data[:, ch]) for ch in range(data.shape[1])
                    ]).astype(np.float32)
                    sf.write(str(out_path), filtered, sr)
                except Exception as exc:
                    logger.warning("Filter failed for %s (%s), writing unfiltered WAV", stem_name, exc)
                    # Write as proper WAV (not a raw copy which may be MP3 with .wav extension)
                    sf.write(str(out_path), data, sr)

                stems[stem_name] = out_path
                logger.debug("Mock stem %s -> %s", stem_name, out_path)

            return SeparationResult(stems=stems)
        except ImportError:
            logger.warning("scipy not available for frequency splitting, copying original")

    # Fallback: convert original to WAV for each stem (avoids MP3-as-WAV issues)
    for stem_name in STEM_NAMES:
        out_path = output_dir / f"{stem_name}.wav"
        if SOUNDFILE_AVAILABLE:
            data, sr = sf.read(str(input_path), dtype="float32", always_2d=True)
            sf.write(str(out_path), data, sr)
        else:
            shutil.copy2(input_path, out_path)
        stems[stem_name] = out_path
        logger.debug("Mock stem %s -> %s (fallback)", stem_name, out_path)

    return SeparationResult(stems=stems)
