"""One-shot structured (JSON-schema-constrained) chat against Ollama.

Used for question generation and grading — NOT the live voice path. Ollama's
``format=<json schema>`` does constrained decoding, so the response content is
(almost) always schema-valid JSON; we still parse defensively and let callers
normalise/fall back. Kept separate from the live ``OllamaLLM`` (which is
streaming, text-only).
"""
from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger("osint.llm.structured")


def _content(response: Any) -> str:
    """Pull the assistant text from an Ollama chat response (dict or object)."""
    try:
        return response["message"]["content"]
    except (TypeError, KeyError):
        return response.message.content  # pydantic ChatResponse


def _extract_json(text: str) -> str:
    """Strip markdown fences and isolate the outermost JSON object.

    MLX-backed Ollama models ignore the ``format`` schema and tend to wrap JSON
    in ```json fences or add stray prose, so we recover the object by slicing
    from the first ``{`` to the last ``}``.
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped[:4].lower() == "json":
            stripped = stripped[4:]
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        return stripped[start : end + 1]
    return stripped


async def chat_json(
    client: Any,
    model: str,
    system: str,
    user: str,
    schema: dict,
    *,
    options: dict | None = None,
    keep_alive: Any = None,
) -> dict:
    """Run a non-streaming schema-constrained chat and return the parsed JSON.

    Raises ``ValueError`` if the model returns content that is not valid JSON
    (callers fall back to a template/neutral result).
    """
    # A generous output budget: the default is small and truncates multi-question
    # / multi-dimension JSON mid-object. Callers may override either field.
    merged_options = {"temperature": 0.4, "num_predict": 3072}
    if options:
        merged_options.update(options)

    response = await client.chat(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        stream=False,
        format=schema,
        think=False,  # heavy models are "thinking" models; reasoning would eat the budget
        options=merged_options,
        keep_alive=keep_alive,
    )
    content = _content(response) or ""
    try:
        parsed = json.loads(_extract_json(content))
    except (json.JSONDecodeError, TypeError) as exc:
        logger.error("structured output was not valid JSON: %s | raw=%r", exc, content[:200])
        raise ValueError("model did not return valid JSON") from exc
    if not isinstance(parsed, dict):
        raise ValueError("model JSON was not an object")
    return parsed
