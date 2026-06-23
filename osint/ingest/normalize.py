"""Normalize extracted document text: tidy whitespace, clamp length."""
from __future__ import annotations

import re
from typing import Final

_TRAILING_WS_RE: Final = re.compile(r"[ \t]+(\n)")
_BLANK_LINES_RE: Final = re.compile(r"\n{3,}")


def normalize(text: str, budget: int) -> str:
    """Strip control noise, collapse blank runs, and clamp to ``budget`` chars."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    cleaned = _TRAILING_WS_RE.sub(r"\1", cleaned)
    cleaned = _BLANK_LINES_RE.sub("\n\n", cleaned).strip()
    if len(cleaned) > budget:
        cleaned = cleaned[:budget].rstrip() + "\n…[truncated]"
    return cleaned
