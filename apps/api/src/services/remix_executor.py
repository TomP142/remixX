"""Remix executor service.

Takes a remix plan and stem file paths, applies per-stem transforms, generates
new audio parts, and produces a final mixed-down remix.

Real mode: uses pedalboard for effects, librosa for time-stretching, and
MusicGen (via transformers) for part generation — only when those libraries
are available.

Mock mode (default): copies or generates short WAV files so the full pipeline
can be exercised without GPU/ML dependencies.
"""

from __future__ import annotations

import logging
import math
import shutil
import struct
import wave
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
    logger.warning("soundfile/numpy not available — executor will write minimal WAV files")

try:
    import pedalboard  # type: ignore[import]
    from pedalboard import (  # type: ignore[import]
        Chorus,
        Compressor,
        Distortion,
        HighpassFilter,
        LowpassFilter,
        Pedalboard,
        Reverb,
    )
    from pedalboard.io import AudioFile  # type: ignore[import]

    PEDALBOARD_AVAILABLE = True
    logger.info("pedalboard available — real audio effects enabled")
except ImportError:
    PEDALBOARD_AVAILABLE = False
    logger.warning("pedalboard not installed — effects running in MOCK mode")

try:
    import librosa  # type: ignore[import]
    import librosa.effects  # type: ignore[import]

    LIBROSA_AVAILABLE = True
    logger.info("librosa available — real time-stretch / pitch-shift enabled")
except ImportError:
    LIBROSA_AVAILABLE = False
    logger.warning("librosa not installed — time-stretch/pitch-shift running in MOCK mode")

try:
    import torch  # type: ignore[import]
    from transformers import AutoProcessor, MusicgenForConditionalGeneration  # type: ignore[import]

    # Only enable MusicGen on GPU — CPU inference is impractically slow
    _has_gpu = torch.cuda.is_available() or (hasattr(torch.backends, "mps") and torch.backends.mps.is_available())
    MUSICGEN_AVAILABLE = _has_gpu
    if MUSICGEN_AVAILABLE:
        logger.info("MusicGen available with GPU — real audio generation enabled")
    else:
        logger.info("MusicGen installed but no GPU — using mock audio generation (much faster)")
except ImportError:
    MUSICGEN_AVAILABLE = False
    logger.warning("transformers not installed — audio generation running in MOCK mode")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MOCK_SAMPLE_RATE: int = 44100
MOCK_DURATION_S: float = 10.0  # length of mock-generated silence/noise clips


# ---------------------------------------------------------------------------
# Effects processing
# ---------------------------------------------------------------------------


def apply_effects(audio_path: str | Path, effects_list: list[dict[str, Any]]) -> Path:
    """Apply a chain of audio effects to `audio_path`.

    Returns the path to the processed file (written next to the original with
    a ``_fx`` suffix).
    """
    audio_path = Path(audio_path)
    out_path = audio_path.with_stem(audio_path.stem + "_fx")

    if not PEDALBOARD_AVAILABLE or not SOUNDFILE_AVAILABLE:
        return _apply_effects_mock(audio_path, out_path)

    return _apply_effects_real(audio_path, out_path, effects_list)


def _apply_effects_real(
    audio_path: Path, out_path: Path, effects_list: list[dict[str, Any]]
) -> Path:
    """Build a pedalboard chain and run the audio through it."""
    logger.info("Applying effects (real) to %s", audio_path)
    board = Pedalboard(_build_pedalboard(effects_list))

    with AudioFile(str(audio_path)) as f:
        audio = f.read(f.frames)
        sr = f.samplerate

    processed = board(audio, sr)

    with AudioFile(str(out_path), "w", samplerate=sr, num_channels=processed.shape[0]) as f:
        f.write(processed)

    logger.debug("Effects written to %s", out_path)
    return out_path


def _build_pedalboard(effects_list: list[dict[str, Any]]) -> list[Any]:
    """Translate the plan's effects dicts to pedalboard plugin instances."""
    plugins: list[Any] = []
    for effect in effects_list:
        effect_type = effect.get("type", "")
        params = effect.get("params", {})
        try:
            if effect_type == "reverb":
                plugins.append(
                    Reverb(
                        room_size=float(params.get("room_size", 0.5)),
                        wet_level=float(params.get("wet", 0.3)),
                        dry_level=1.0 - float(params.get("wet", 0.3)),
                    )
                )
            elif effect_type == "compressor":
                plugins.append(
                    Compressor(
                        threshold_db=float(params.get("threshold", -20)),
                        ratio=float(params.get("ratio", 4.0)),
                    )
                )
            elif effect_type == "eq":
                low_cut = float(params.get("low_cut", 0))
                if low_cut > 0:
                    plugins.append(HighpassFilter(cutoff_frequency_hz=low_cut))
            elif effect_type == "chorus":
                plugins.append(
                    Chorus(
                        rate_hz=float(params.get("rate", 1.0)),
                        depth=float(params.get("depth", 0.25)),
                    )
                )
            elif effect_type == "distortion":
                plugins.append(
                    Distortion(drive_db=float(params.get("drive", 0.2)) * 100)
                )
            # delay is not available as a pedalboard primitive; skip gracefully
        except Exception as exc:
            logger.warning("Skipping effect %s due to error: %s", effect_type, exc)
    return plugins


def _apply_effects_mock(audio_path: Path, out_path: Path) -> Path:
    """Mock effects: just copy the file unchanged."""
    logger.info("Applying effects (mock) to %s", audio_path)
    shutil.copy2(audio_path, out_path)
    return out_path


# ---------------------------------------------------------------------------
# Time stretching
# ---------------------------------------------------------------------------


def time_stretch(audio_path: str | Path, original_bpm: float, target_bpm: float) -> Path:
    """Stretch `audio_path` to match `target_bpm`.

    Returns the path to the stretched file (``_stretched`` suffix).
    """
    audio_path = Path(audio_path)
    out_path = audio_path.with_stem(audio_path.stem + "_stretched")

    if abs(original_bpm - target_bpm) < 0.5:
        # No meaningful stretch needed
        shutil.copy2(audio_path, out_path)
        return out_path

    rate = target_bpm / original_bpm

    if LIBROSA_AVAILABLE and SOUNDFILE_AVAILABLE:
        return _time_stretch_real(audio_path, out_path, rate)

    return _time_stretch_mock(audio_path, out_path)


def _time_stretch_real(audio_path: Path, out_path: Path, rate: float) -> Path:
    logger.info("Time-stretching (real) %s by %.3f", audio_path, rate)
    y, sr = librosa.load(str(audio_path), sr=None, mono=False)
    if y.ndim == 1:
        stretched = librosa.effects.time_stretch(y=y, rate=rate)
    else:
        # Process each channel
        import numpy as np

        stretched = np.stack(
            [librosa.effects.time_stretch(y=ch, rate=rate) for ch in y]
        )
    sf.write(str(out_path), stretched.T if stretched.ndim > 1 else stretched, sr)
    return out_path


def _time_stretch_mock(audio_path: Path, out_path: Path) -> Path:
    logger.info("Time-stretching (mock) %s — copying unchanged", audio_path)
    shutil.copy2(audio_path, out_path)
    return out_path


# ---------------------------------------------------------------------------
# Pitch shifting
# ---------------------------------------------------------------------------


def pitch_shift(audio_path: str | Path, semitones: int) -> Path:
    """Pitch-shift `audio_path` by `semitones` half-steps.

    Returns the path to the shifted file (``_shifted`` suffix).
    """
    audio_path = Path(audio_path)
    out_path = audio_path.with_stem(audio_path.stem + "_shifted")

    if semitones == 0:
        shutil.copy2(audio_path, out_path)
        return out_path

    if LIBROSA_AVAILABLE and SOUNDFILE_AVAILABLE:
        return _pitch_shift_real(audio_path, out_path, semitones)

    return _pitch_shift_mock(audio_path, out_path)


def _pitch_shift_real(audio_path: Path, out_path: Path, semitones: int) -> Path:
    logger.info("Pitch-shifting (real) %s by %d semitones", audio_path, semitones)
    y, sr = librosa.load(str(audio_path), sr=None, mono=True)
    shifted = librosa.effects.pitch_shift(y=y, sr=sr, n_steps=semitones)
    sf.write(str(out_path), shifted, sr)
    return out_path


def _pitch_shift_mock(audio_path: Path, out_path: Path) -> Path:
    logger.info("Pitch-shifting (mock) — copying unchanged")
    shutil.copy2(audio_path, out_path)
    return out_path


# ---------------------------------------------------------------------------
# Audio generation (MusicGen)
# ---------------------------------------------------------------------------


def generate_audio(
    prompt: str,
    duration: float,
    output_path: str | Path,
    melody_conditioning_path: str | Path | None = None,
) -> Path:
    """Generate audio from a text prompt.

    Args:
        prompt: Text description of the audio to generate.
        duration: Desired duration in seconds.
        output_path: Where to write the generated WAV.
        melody_conditioning_path: Optional stem to use as melody conditioning.

    Returns:
        The output path.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if MUSICGEN_AVAILABLE:
        try:
            return _generate_audio_real(prompt, duration, output_path, melody_conditioning_path)
        except Exception as exc:
            logger.warning("MusicGen generation failed (%s) — falling back to mock", exc)

    return _generate_audio_mock(prompt, duration, output_path)


def _generate_audio_real(
    prompt: str,
    duration: float,
    output_path: Path,
    melody_conditioning_path: Path | None,
) -> Path:
    logger.info("Generating audio (MusicGen) for prompt: %s", prompt[:60])

    processor = AutoProcessor.from_pretrained("facebook/musicgen-small")
    model = MusicgenForConditionalGeneration.from_pretrained("facebook/musicgen-small")

    inputs = processor(text=[prompt], padding=True, return_tensors="pt")

    max_new_tokens = int(duration * 50)  # ~50 tokens/s for musicgen-small
    audio_values = model.generate(**inputs, max_new_tokens=max_new_tokens)

    import numpy as np

    audio_data = audio_values[0, 0].numpy()
    sr = model.config.audio_encoder.sampling_rate
    sf.write(str(output_path), audio_data, sr)
    logger.info("Generated audio written to %s", output_path)
    return output_path


def _generate_audio_mock(prompt: str, duration: float, output_path: Path) -> Path:
    """Write a short WAV containing a gentle sine tone so it's non-silent."""
    logger.info("Generating audio (mock) for prompt: %s", prompt[:60])
    sr = MOCK_SAMPLE_RATE
    n_samples = int(sr * min(duration, 10.0))  # cap mock at 10 s

    if SOUNDFILE_AVAILABLE:
        import numpy as np

        # 220 Hz sine wave at -18 dBFS so waveforms look meaningful
        t = np.linspace(0, n_samples / sr, n_samples, endpoint=False)
        tone = (np.sin(2 * math.pi * 220 * t) * 0.125).astype(np.float32)
        sf.write(str(output_path), tone, sr)
    else:
        _write_minimal_wav(output_path, sr, n_samples)

    logger.debug("Mock audio written to %s", output_path)
    return output_path


def _write_minimal_wav(path: Path, sr: int, n_samples: int) -> None:
    """Write a minimal PCM WAV with a 220 Hz sine without numpy."""
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n_samples):
            sample = int(32767 * 0.125 * math.sin(2 * math.pi * 220 * i / sr))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))


# ---------------------------------------------------------------------------
# Volume adjustment
# ---------------------------------------------------------------------------


def apply_volume(audio_path: str | Path, volume_db: float) -> Path:
    """Scale the audio amplitude by `volume_db` decibels.

    Returns the path to the adjusted file (``_vol`` suffix).
    """
    audio_path = Path(audio_path)
    out_path = audio_path.with_stem(audio_path.stem + "_vol")

    if abs(volume_db) < 0.1:
        shutil.copy2(audio_path, out_path)
        return out_path

    if SOUNDFILE_AVAILABLE:
        import numpy as np

        data, sr = sf.read(str(audio_path), dtype="float32", always_2d=True)
        gain = 10 ** (volume_db / 20.0)
        data = np.clip(data * gain, -1.0, 1.0).astype(np.float32)
        sf.write(str(out_path), data, sr)
    else:
        shutil.copy2(audio_path, out_path)

    return out_path


# ---------------------------------------------------------------------------
# Track mixing
# ---------------------------------------------------------------------------


def mix_tracks(
    tracks: list[dict[str, Any]],
    output_path: str | Path,
) -> Path:
    """Mix multiple audio tracks into a single stereo file.

    Args:
        tracks: List of dicts with keys ``path`` (str/Path) and
            ``volume_db`` (float, default 0.0).
        output_path: Where to write the mix.

    Returns:
        The output path.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if SOUNDFILE_AVAILABLE:
        try:
            return _mix_tracks_real(tracks, output_path)
        except Exception as exc:
            logger.warning("Real mixing failed (%s) — falling back to mock", exc)

    return _mix_tracks_mock(tracks, output_path)


def _mix_tracks_real(tracks: list[dict[str, Any]], output_path: Path) -> Path:
    import numpy as np

    logger.info("Mixing %d tracks (real)", len(tracks))

    mixed: np.ndarray | None = None
    sr_out: int = MOCK_SAMPLE_RATE

    for track in tracks:
        path = Path(track["path"])
        if not path.exists():
            logger.warning("Skipping missing track: %s", path)
            continue

        vol_db = float(track.get("volume_db", 0.0))
        gain = 10 ** (vol_db / 20.0)

        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
        data = data * gain

        if mixed is None:
            mixed = data
            sr_out = sr
        else:
            # Pad shorter arrays
            if len(data) < len(mixed):
                data = np.pad(data, ((0, len(mixed) - len(data)), (0, 0)))
            elif len(data) > len(mixed):
                mixed = np.pad(mixed, ((0, len(data) - len(mixed)), (0, 0)))
            mixed = mixed + data

    if mixed is None:
        # No valid tracks — write silence
        mixed = np.zeros((MOCK_SAMPLE_RATE * 10, 2), dtype=np.float32)

    # Normalise to prevent clipping
    peak = float(np.max(np.abs(mixed)))
    if peak > 1.0:
        mixed = mixed / peak

    sf.write(str(output_path), mixed, sr_out)
    logger.info("Mix written to %s", output_path)
    return output_path


def _mix_tracks_mock(tracks: list[dict[str, Any]], output_path: Path) -> Path:
    """Copy the first available track as the mix output."""
    logger.info("Mixing (mock) %d tracks", len(tracks))
    for track in tracks:
        path = Path(track["path"])
        if path.exists():
            shutil.copy2(path, output_path)
            return output_path

    # Nothing to copy — write minimal silence
    _write_minimal_wav(output_path, MOCK_SAMPLE_RATE, MOCK_SAMPLE_RATE * 10)
    return output_path


# ---------------------------------------------------------------------------
# High-level stem processor
# ---------------------------------------------------------------------------


def process_stem(
    stem_name: str,
    stem_path: str | Path,
    stem_config: dict[str, Any],
    original_bpm: float,
    target_bpm: float,
    output_dir: str | Path,
) -> Path:
    """Apply all transforms defined in `stem_config` to a stem file.

    Chain: time_stretch → pitch_shift → effects → volume.
    Returns the path to the final processed stem.
    """
    current_path = Path(stem_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Processing stem '%s' from %s", stem_name, current_path)

    # 1. Time stretch
    if stem_config.get("time_stretch", False):
        stretched = time_stretch(current_path, original_bpm, target_bpm)
        # Move into output_dir to avoid cluttering the stems directory
        dest = output_dir / stretched.name
        shutil.move(str(stretched), dest)
        current_path = dest

    # 2. Pitch shift
    semitones = int(stem_config.get("pitch_shift_semitones", 0))
    if semitones != 0:
        shifted = pitch_shift(current_path, semitones)
        dest = output_dir / shifted.name
        shutil.move(str(shifted), dest)
        current_path = dest

    # 3. Effects chain
    effects = stem_config.get("effects", [])
    if effects:
        effected = apply_effects(current_path, effects)
        dest = output_dir / effected.name
        shutil.move(str(effected), dest)
        current_path = dest

    # 4. Volume
    vol_db = float(stem_config.get("volume_db", 0.0))
    if abs(vol_db) >= 0.1:
        adjusted = apply_volume(current_path, vol_db)
        dest = output_dir / adjusted.name
        shutil.move(str(adjusted), dest)
        current_path = dest

    # Rename to a clean final path
    final_path = output_dir / f"{stem_name}_processed.wav"
    shutil.copy2(current_path, final_path)
    logger.info("Processed stem '%s' -> %s", stem_name, final_path)
    return final_path
