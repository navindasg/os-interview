"""Shared heavy-model (gemma4:26b-mlx) client for question-gen and grading.

One async Ollama client, used only off the voice path. We do NOT pin the model
resident (a short keep-alive) so it doesn't hold ~16 GB next to the live model
during the interview; the first call after idle pays a reload, which is fine
because neither caller is latency-sensitive.
"""
from __future__ import annotations

import logging
from typing import Any

from osint import config
from osint.llm.structured import chat_json

logger = logging.getLogger("osint.llm.heavy")


class HeavyModel:
    """Lazily-connected wrapper around the heavy Ollama model."""

    def __init__(self, model: str | None = None, host: str | None = None) -> None:
        self._model = model or config.HEAVY_MODEL
        self._host = host or config.OLLAMA_HOST
        self._client: Any = None

    async def load(self) -> None:
        """Create the async client (cheap — the model loads on first chat)."""
        from ollama import AsyncClient

        self._client = AsyncClient(host=self._host)
        logger.info("heavy model client ready (%s @ %s)", self._model, self._host)

    def _require_client(self) -> Any:
        if self._client is None:
            raise RuntimeError("HeavyModel.load() must be called before use")
        return self._client

    async def chat_json(
        self, system: str, user: str, schema: dict, *, options: dict | None = None
    ) -> dict:
        """Schema-constrained JSON chat with the heavy model."""
        return await chat_json(
            self._require_client(),
            self._model,
            system,
            user,
            schema,
            options=options,
            keep_alive=config.HEAVY_KEEP_ALIVE,
        )

    async def aclose(self) -> None:
        self._client = None
