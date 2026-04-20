"""Remix planner service.

Takes audio analysis results + a user prompt and produces a structured JSON
remix plan describing per-stem transforms, BPM/key targets, and any new parts
to generate.

Mock mode (default): derives a plan from keywords in the prompt using simple
heuristics so the full pipeline can be exercised without an LLM API key.

Real mode: calls the Anthropic Claude API to generate a plan when
ANTHROPIC_API_KEY is set in the environment.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional Anthropic import
# ---------------------------------------------------------------------------
try:
    import anthropic as anthropic_lib  # type: ignore[import]

    ANTHROPIC_AVAILABLE = True
    logger.info("anthropic SDK available — remix planner can use Claude API")
except ImportError:
    ANTHROPIC_AVAILABLE = False
    logger.warning("anthropic not installed — remix planner running in MOCK mode")

from src.core.config import settings as _settings

ANTHROPIC_API_KEY: str | None = _settings.ANTHROPIC_API_KEY
USE_REAL_LLM: bool = ANTHROPIC_AVAILABLE and bool(ANTHROPIC_API_KEY)

# ---------------------------------------------------------------------------
# Genre heuristic database
# ---------------------------------------------------------------------------

_GENRE_HEURISTICS: dict[str, dict[str, Any]] = {
    "hardstyle": {
        "aliases": ["hard style", "rawstyle", "euphoric hardstyle"],
        "target_bpm": 150.0,
        "genre_label": "hardstyle",
        "per_stem": {
            "vocals": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.7, "wet": 0.3}},
                    {"type": "eq", "params": {"low_cut": 200, "high_boost": 3.0}},
                ],
                "volume_db": -2.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "drums": {
                "effects": [
                    {"type": "compressor", "params": {"threshold": -10, "ratio": 10.0}},
                    {"type": "distortion", "params": {"drive": 0.4}},
                    {"type": "eq", "params": {"low_cut": 40, "high_boost": 5.0}},
                ],
                "volume_db": 4.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "bass": {
                "effects": [
                    {"type": "distortion", "params": {"drive": 0.6}},
                    {"type": "compressor", "params": {"threshold": -12, "ratio": 8.0}},
                    {"type": "eq", "params": {"low_cut": 30, "high_boost": 2.0}},
                ],
                "volume_db": 3.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "other": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.6, "wet": 0.25}},
                    {"type": "distortion", "params": {"drive": 0.2}},
                ],
                "volume_db": -3.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
        },
        "generate_parts": [
            {
                "name": "hardstyle_kick",
                "prompt": "hardstyle reverse bass kick pattern, 150 BPM, punchy distorted kicks, euphoric hardstyle",
                "duration_seconds": 30.0,
                "volume_db": 3.0,
                "melody_conditioning_stem": None,
            }
        ],
    },
    "drum and bass": {
        "aliases": ["dnb", "drum & bass", "drum n bass", "liquid dnb", "neurofunk"],
        "target_bpm": 174.0,
        "genre_label": "drum and bass",
        "per_stem": {
            "vocals": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.6, "wet": 0.3}},
                    {"type": "eq", "params": {"low_cut": 200, "high_boost": 2.0}},
                ],
                "volume_db": -3.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "drums": {
                "effects": [
                    {"type": "compressor", "params": {"threshold": -18, "ratio": 6.0}},
                    {"type": "eq", "params": {"low_cut": 60, "high_boost": 4.0}},
                ],
                "volume_db": 3.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "bass": {
                "effects": [
                    {"type": "distortion", "params": {"drive": 0.3}},
                    {"type": "eq", "params": {"low_cut": 40, "high_boost": 0.0}},
                ],
                "volume_db": 2.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "other": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.5, "wet": 0.2}},
                ],
                "volume_db": -4.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
        },
        "generate_parts": [
            {
                "name": "dnb_beat",
                "prompt": "fast breakbeat drum loop, 174 BPM, drum and bass style, punchy kicks and snares",
                "duration_seconds": 30.0,
                "volume_db": 2.0,
                "melody_conditioning_stem": None,
            }
        ],
    },
    "lo-fi": {
        "aliases": ["lofi", "lo fi", "lo-fi hip hop", "chill hop", "chillhop"],
        "target_bpm": 85.0,
        "genre_label": "lo-fi hip hop",
        "per_stem": {
            "vocals": {
                "effects": [
                    {"type": "eq", "params": {"low_cut": 300, "high_boost": -2.0}},
                    {"type": "reverb", "params": {"room_size": 0.4, "wet": 0.4}},
                ],
                "volume_db": -5.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "drums": {
                "effects": [
                    {"type": "compressor", "params": {"threshold": -24, "ratio": 2.0}},
                ],
                "volume_db": -2.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "bass": {
                "effects": [
                    {"type": "eq", "params": {"low_cut": 80, "high_boost": -1.0}},
                ],
                "volume_db": 0.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "other": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.7, "wet": 0.5}},
                    {"type": "chorus", "params": {"rate": 0.5, "depth": 0.3}},
                ],
                "volume_db": -1.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
        },
        "generate_parts": [
            {
                "name": "lofi_beat",
                "prompt": "lo-fi hip hop beat, vinyl crackle, mellow, 85 BPM, jazzy chords",
                "duration_seconds": 30.0,
                "volume_db": 0.0,
                "melody_conditioning_stem": "other",
            }
        ],
    },
    "house": {
        "aliases": ["deep house", "tech house", "house music", "progressive house"],
        "target_bpm": 124.0,
        "genre_label": "house",
        "per_stem": {
            "vocals": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.5, "wet": 0.25}},
                    {"type": "delay", "params": {"delay_seconds": 0.125, "feedback": 0.3}},
                ],
                "volume_db": -2.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "drums": {
                "effects": [
                    {"type": "compressor", "params": {"threshold": -12, "ratio": 4.0}},
                ],
                "volume_db": 2.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "bass": {
                "effects": [
                    {"type": "eq", "params": {"low_cut": 50, "high_boost": 1.0}},
                    {"type": "compressor", "params": {"threshold": -20, "ratio": 3.0}},
                ],
                "volume_db": 1.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "other": {
                "effects": [
                    {"type": "chorus", "params": {"rate": 1.0, "depth": 0.4}},
                ],
                "volume_db": -1.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
        },
        "generate_parts": [
            {
                "name": "house_groove",
                "prompt": "four-on-the-floor house beat, 124 BPM, hi-hats and claps, electronic",
                "duration_seconds": 30.0,
                "volume_db": 1.0,
                "melody_conditioning_stem": None,
            }
        ],
    },
    "trap": {
        "aliases": ["trap music", "hi-hat trap", "melodic trap"],
        "target_bpm": 140.0,
        "genre_label": "trap",
        "per_stem": {
            "vocals": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.8, "wet": 0.35}},
                    {"type": "delay", "params": {"delay_seconds": 0.25, "feedback": 0.4}},
                ],
                "volume_db": -1.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "drums": {
                "effects": [
                    {"type": "compressor", "params": {"threshold": -15, "ratio": 8.0}},
                ],
                "volume_db": 4.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "bass": {
                "effects": [
                    {"type": "distortion", "params": {"drive": 0.2}},
                ],
                "volume_db": 3.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "other": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.6, "wet": 0.3}},
                ],
                "volume_db": -2.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
        },
        "generate_parts": [
            {
                "name": "trap_beat",
                "prompt": "trap beat, 140 BPM, 808 bass, rapid hi-hats, dark atmospheric",
                "duration_seconds": 30.0,
                "volume_db": 2.0,
                "melody_conditioning_stem": None,
            }
        ],
    },
    "jazz": {
        "aliases": ["jazz fusion", "acid jazz", "bebop", "smooth jazz"],
        "target_bpm": 120.0,
        "genre_label": "jazz",
        "per_stem": {
            "vocals": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.3, "wet": 0.15}},
                ],
                "volume_db": -2.0,
                "time_stretch": False,
                "pitch_shift_semitones": 0,
            },
            "drums": {
                "effects": [
                    {"type": "eq", "params": {"low_cut": 40, "high_boost": 1.0}},
                ],
                "volume_db": -1.0,
                "time_stretch": False,
                "pitch_shift_semitones": 0,
            },
            "bass": {
                "effects": [
                    {"type": "eq", "params": {"low_cut": 60, "high_boost": 0.0}},
                ],
                "volume_db": 0.0,
                "time_stretch": False,
                "pitch_shift_semitones": 0,
            },
            "other": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.4, "wet": 0.2}},
                    {"type": "chorus", "params": {"rate": 0.3, "depth": 0.2}},
                ],
                "volume_db": -1.0,
                "time_stretch": False,
                "pitch_shift_semitones": 0,
            },
        },
        "generate_parts": [
            {
                "name": "jazz_solo",
                "prompt": "jazz piano improvisation, warm tone, melodic, 120 BPM swing",
                "duration_seconds": 30.0,
                "volume_db": -3.0,
                "melody_conditioning_stem": "other",
            }
        ],
    },
    "ambient": {
        "aliases": ["ambient music", "atmospheric", "drone", "soundscape", "chill"],
        "target_bpm": 70.0,
        "genre_label": "ambient",
        "per_stem": {
            "vocals": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.95, "wet": 0.7}},
                    {"type": "delay", "params": {"delay_seconds": 0.5, "feedback": 0.6}},
                    {"type": "eq", "params": {"low_cut": 200, "high_boost": -3.0}},
                ],
                "volume_db": -6.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "drums": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.9, "wet": 0.6}},
                ],
                "volume_db": -8.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "bass": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.7, "wet": 0.4}},
                    {"type": "eq", "params": {"low_cut": 80, "high_boost": -2.0}},
                ],
                "volume_db": -4.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
            "other": {
                "effects": [
                    {"type": "reverb", "params": {"room_size": 0.95, "wet": 0.8}},
                    {"type": "chorus", "params": {"rate": 0.2, "depth": 0.6}},
                    {"type": "delay", "params": {"delay_seconds": 0.75, "feedback": 0.5}},
                ],
                "volume_db": 0.0,
                "time_stretch": True,
                "pitch_shift_semitones": 0,
            },
        },
        "generate_parts": [
            {
                "name": "ambient_texture",
                "prompt": "ethereal ambient pad, slow attack, evolving texture, atmospheric and spacious",
                "duration_seconds": 30.0,
                "volume_db": -2.0,
                "melody_conditioning_stem": "other",
            }
        ],
    },
}

# Default / fallback genre when none is detected
_DEFAULT_GENRE = "lo-fi"

# ---------------------------------------------------------------------------
# LLM system prompt
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are a music production AI. Given an original song's analysis (BPM, key, time signature) and a user remix prompt, produce a structured JSON remix plan.

Respond with ONLY valid JSON — no markdown, no explanation. The JSON must match this schema exactly:

{
  "target_bpm": <float>,
  "target_key": <string or null>,
  "genre": <string>,
  "per_stem_transforms": {
    "<stem_name>": {
      "effects": [{"type": <string>, "params": {<key>: <value>}}],
      "volume_db": <float>,
      "time_stretch": <bool>,
      "pitch_shift_semitones": <int>
    }
  },
  "generate_parts": [
    {
      "name": <string>,
      "prompt": <string>,
      "duration_seconds": <float>,
      "volume_db": <float>,
      "melody_conditioning_stem": <string or null>
    }
  ]
}

Stems are: vocals, drums, bass, other.
Effect types: reverb, compressor, eq, delay, chorus, distortion.
Be creative but realistic. Choose target_bpm appropriate for the genre.
"""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_plan(
    prompt: str,
    original_bpm: float,
    original_key: str | None = None,
    time_signature: str = "4/4",
) -> dict[str, Any]:
    """Generate a remix plan from a user prompt and analysis results.

    Returns a dict conforming to the plan schema described in the module
    docstring. Always succeeds — falls back to mock if LLM call fails.
    """
    if USE_REAL_LLM:
        try:
            return _generate_plan_llm(prompt, original_bpm, original_key, time_signature)
        except Exception as exc:
            logger.warning("LLM plan generation failed (%s) — falling back to mock", exc)

    return _generate_plan_mock(prompt, original_bpm, original_key)


def generate_delta_plan(
    original_plan: dict[str, Any],
    evaluation_feedback: str,
    original_bpm: float,
    original_key: str | None = None,
) -> dict[str, Any]:
    """Generate an updated plan that addresses evaluation feedback.

    Modifies the original plan based on the feedback text, or calls the LLM
    if available. Always returns a full plan dict.
    """
    if USE_REAL_LLM:
        try:
            return _generate_delta_plan_llm(original_plan, evaluation_feedback, original_bpm, original_key)
        except Exception as exc:
            logger.warning("LLM delta plan generation failed (%s) — falling back to mock delta", exc)

    return _generate_delta_plan_mock(original_plan, evaluation_feedback)


# ---------------------------------------------------------------------------
# Mock plan generation
# ---------------------------------------------------------------------------


def _detect_genre(prompt: str) -> str:
    """Return a genre key from _GENRE_HEURISTICS by matching prompt keywords."""
    prompt_lower = prompt.lower()
    for genre_key, info in _GENRE_HEURISTICS.items():
        if genre_key in prompt_lower:
            return genre_key
        for alias in info["aliases"]:
            if alias in prompt_lower:
                return genre_key
    return _DEFAULT_GENRE


def _detect_pitch_shift(prompt: str) -> int:
    """Extract semitone shift from phrases like 'up a fifth' or '+3 semitones'."""
    match = re.search(r"([+-]?\d+)\s*semitone", prompt, re.IGNORECASE)
    if match:
        return int(match.group(1))
    if re.search(r"\bup\s+a\s+fifth\b", prompt, re.IGNORECASE):
        return 7
    if re.search(r"\bdown\s+a\s+fifth\b", prompt, re.IGNORECASE):
        return -7
    if re.search(r"\bup\s+an?\s+octave\b", prompt, re.IGNORECASE):
        return 12
    if re.search(r"\bdown\s+an?\s+octave\b", prompt, re.IGNORECASE):
        return -12
    return 0


def _generate_plan_mock(
    prompt: str,
    original_bpm: float,
    original_key: str | None,
) -> dict[str, Any]:
    """Heuristic plan generation without an LLM."""
    genre_key = _detect_genre(prompt)
    heuristic = _GENRE_HEURISTICS[genre_key]
    pitch_shift = _detect_pitch_shift(prompt)

    # Build per_stem_transforms, applying any global pitch shift
    per_stem: dict[str, Any] = {}
    for stem_name, stem_config in heuristic["per_stem"].items():
        stem = {
            "effects": [dict(e) for e in stem_config["effects"]],
            "volume_db": stem_config["volume_db"],
            "time_stretch": stem_config["time_stretch"],
            "pitch_shift_semitones": pitch_shift or stem_config.get("pitch_shift_semitones", 0),
        }
        per_stem[stem_name] = stem

    plan: dict[str, Any] = {
        "target_bpm": heuristic["target_bpm"],
        "target_key": original_key,
        "genre": heuristic["genre_label"],
        "per_stem_transforms": per_stem,
        "generate_parts": list(heuristic["generate_parts"]),
    }

    logger.info(
        "Mock plan generated: genre=%s, target_bpm=%.1f",
        heuristic["genre_label"],
        heuristic["target_bpm"],
    )
    return plan


def _generate_delta_plan_mock(
    original_plan: dict[str, Any],
    evaluation_feedback: str,
) -> dict[str, Any]:
    """Apply heuristic adjustments based on evaluation feedback text."""
    import copy

    plan = copy.deepcopy(original_plan)
    feedback_lower = evaluation_feedback.lower()

    # Increase drum volume if drums are weak
    if any(w in feedback_lower for w in ["drums too quiet", "weak drums", "more punch"]):
        if "drums" in plan["per_stem_transforms"]:
            plan["per_stem_transforms"]["drums"]["volume_db"] = (
                plan["per_stem_transforms"]["drums"].get("volume_db", 0.0) + 2.0
            )

    # Reduce bass if it's overwhelming
    if any(w in feedback_lower for w in ["too much bass", "bass heavy", "muddy"]):
        if "bass" in plan["per_stem_transforms"]:
            plan["per_stem_transforms"]["bass"]["volume_db"] = (
                plan["per_stem_transforms"]["bass"].get("volume_db", 0.0) - 2.0
            )

    # Add more reverb if the mix sounds dry
    if any(w in feedback_lower for w in ["dry", "lacks space", "no reverb", "flat"]):
        for stem in plan["per_stem_transforms"].values():
            has_reverb = any(e["type"] == "reverb" for e in stem.get("effects", []))
            if not has_reverb:
                stem["effects"].append({"type": "reverb", "params": {"room_size": 0.4, "wet": 0.2}})

    # Adjust BPM slightly if energy is wrong
    if any(w in feedback_lower for w in ["too slow", "needs more energy"]):
        plan["target_bpm"] = min(plan.get("target_bpm", 120.0) + 5.0, 200.0)
    if any(w in feedback_lower for w in ["too fast", "frantic", "rushed"]):
        plan["target_bpm"] = max(plan.get("target_bpm", 120.0) - 5.0, 60.0)

    logger.info("Delta plan applied heuristics from feedback: %s", evaluation_feedback[:80])
    return plan


# ---------------------------------------------------------------------------
# Real LLM plan generation
# ---------------------------------------------------------------------------


def _generate_plan_llm(
    prompt: str,
    original_bpm: float,
    original_key: str | None,
    time_signature: str,
) -> dict[str, Any]:
    """Call the Anthropic Claude API to generate a remix plan."""
    client = anthropic_lib.Anthropic(api_key=ANTHROPIC_API_KEY)

    user_message = (
        f"Original song: BPM={original_bpm:.1f}, key={original_key or 'unknown'}, "
        f"time_signature={time_signature}\n\nRemix request: {prompt}"
    )

    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=2048,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    raw_text = response.content[0].text.strip()
    plan = json.loads(raw_text)
    logger.info("LLM plan generated: genre=%s, target_bpm=%.1f", plan.get("genre"), plan.get("target_bpm"))
    return plan


def _generate_delta_plan_llm(
    original_plan: dict[str, Any],
    evaluation_feedback: str,
    original_bpm: float,
    original_key: str | None,
) -> dict[str, Any]:
    """Call the Anthropic Claude API to update an existing plan."""
    client = anthropic_lib.Anthropic(api_key=ANTHROPIC_API_KEY)

    system = (
        _SYSTEM_PROMPT
        + "\n\nYou will be given an existing remix plan and evaluation feedback. "
        "Modify only the parts that address the feedback. Return the full updated plan as JSON."
    )

    user_message = (
        f"Existing plan:\n{json.dumps(original_plan, indent=2)}\n\n"
        f"Evaluation feedback: {evaluation_feedback}\n\n"
        "Produce an updated plan that fixes the issues described."
    )

    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=2048,
        system=system,
        messages=[{"role": "user", "content": user_message}],
    )

    raw_text = response.content[0].text.strip()
    plan = json.loads(raw_text)
    logger.info("LLM delta plan generated")
    return plan
