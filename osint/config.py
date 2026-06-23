"""Central configuration: model tags, slot specs, budgets and feature toggles.

Every value is a module-level ``Final`` with an environment-variable override so
the app can be retuned without code edits. Importing this module is cheap (stdlib
only) — no Ollama, no MLX — so the pure-logic layers can read budgets freely.
"""
from __future__ import annotations

import os
from typing import Final


def _env_str(name: str, default: str) -> str:
    """Return the env var ``name`` or ``default`` (empty string falls back too)."""
    return os.environ.get(name, "").strip() or default


def _env_int(name: str, default: int) -> int:
    """Return the env var ``name`` parsed as int, or ``default`` when unset/invalid."""
    raw = os.environ.get(name, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


# --- Models -------------------------------------------------------------------
# The heavy model designs questions and grades the interview (off the voice path).
# The small/live model runs the real-time voice turns (osvoice's default).
HEAVY_MODEL: Final = _env_str("OSINT_HEAVY_MODEL", "gemma4:26b-mlx")
LIVE_MODEL: Final = _env_str("OSINT_LIVE_MODEL", "gemma4:e4b-mlx")
# The heavy model runs only off the voice path (question-gen, grading). A short
# keep-alive lets it stay warm across one interview without pinning ~16 GB of RAM
# resident next to the live model for the whole session.
HEAVY_KEEP_ALIVE: Final = _env_str("OSINT_HEAVY_KEEP_ALIVE", "10m")

# osvoice slot specs for the voice pipeline. The lm slot is the live model.
STT_SPEC: Final = _env_str("OSINT_STT_SPEC", "parakeet:mlx-community/parakeet-tdt-0.6b-v3")
TTS_SPEC: Final = _env_str("OSINT_TTS_SPEC", "kokoro:af_heart")
LM_SPEC: Final = f"ollama:{LIVE_MODEL}"

OLLAMA_HOST: Final = _env_str("OLLAMA_HOST", "http://127.0.0.1:11434")

# --- Ingestion budgets (chars) ------------------------------------------------
# Clamp extracted text so the heavy-model prompt stays bounded and the live model
# never sees raw multi-page blobs.
RESUME_CHAR_BUDGET: Final = _env_int("OSINT_RESUME_CHARS", 6000)
JD_CHAR_BUDGET: Final = _env_int("OSINT_JD_CHARS", 4000)
NOTES_CHAR_BUDGET: Final = _env_int("OSINT_NOTES_CHARS", 2000)

# --- Question generation ------------------------------------------------------
QUESTION_COUNT: Final = _env_int("OSINT_QUESTION_COUNT", 8)
QUESTION_COUNT_MIN: Final = 6
QUESTION_COUNT_MAX: Final = 12

# --- Live interview context ---------------------------------------------------
# Small raw history window: durable knowledge (instructions, asked questions,
# next question) lives in the system prompt rebuilt each turn, so the raw
# transcript window stays tight. See osint/interview/prompt_builder.py.
HISTORY_TURNS: Final = _env_int("OSINT_HISTORY_TURNS", 2)
# A user reply shorter than this (chars, stripped) is treated as non-substantive
# for the rule-based "answered" heuristic.
MIN_ANSWER_CHARS: Final = _env_int("OSINT_MIN_ANSWER_CHARS", 12)
# Deterministic fallback length for an answer summary when the off-path model
# summary has not landed yet.
ANSWER_SUMMARY_CHARS: Final = _env_int("OSINT_ANSWER_SUMMARY_CHARS", 200)

# --- Tools / search -----------------------------------------------------------
# Pluggable coding-problem search backend: "ddgs" (keyless web, default),
# "bank" (offline curated set), or "tavily" (keyed; needs TAVILY_API_KEY).
SEARCH_BACKEND: Final = _env_str("OSINT_SEARCH_BACKEND", "ddgs")
SEARCH_MAX_RESULTS: Final = _env_int("OSINT_SEARCH_MAX_RESULTS", 4)
SEARCH_TIMEOUT_SECONDS: Final = _env_int("OSINT_SEARCH_TIMEOUT", 8)
TAVILY_API_KEY: Final = _env_str("TAVILY_API_KEY", "")

# --- Session store ------------------------------------------------------------
SESSION_TTL_SECONDS: Final = _env_int("OSINT_SESSION_TTL", 3600)
SESSION_SWEEP_SECONDS: Final = _env_int("OSINT_SESSION_SWEEP", 300)

# --- Server -------------------------------------------------------------------
DEFAULT_HOST: Final = _env_str("OSINT_HOST", "127.0.0.1")
DEFAULT_PORT: Final = _env_int("OSINT_PORT", 9754)
# Hard cap on resume upload size (bytes) — read incrementally and reject early
# so a huge upload can't exhaust memory before extraction.
MAX_UPLOAD_BYTES: Final = _env_int("OSINT_MAX_UPLOAD_BYTES", 10 * 1024 * 1024)
