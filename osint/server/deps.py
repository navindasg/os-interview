"""Server runtime: build + load the shared providers, models, and stores.

Mirrors osvoice's "load once, share across connections" model. STT/TTS/live-LM
are osvoice providers resolved from specs; the heavy model and the session store
are interview-layer singletons. Heavy backends load lazily inside each provider's
``load()`` so importing this module stays cheap.
"""
from __future__ import annotations

import logging

from osvoice import registry

from osint import config
from osint.llm.heavy import HeavyModel
from osint.session.store import SessionStore
from osint.tools.default import build_default_registry

logger = logging.getLogger("osint.server.deps")


class Runtime:
    """Shared, app-lifetime singletons."""

    def __init__(self) -> None:
        self.stt = registry.resolve("stt", config.STT_SPEC)
        self.tts = registry.resolve("tts", config.TTS_SPEC)
        self.lm_live = registry.resolve("lm", config.LM_SPEC)
        self.heavy = HeavyModel()
        self.tools = build_default_registry()
        self.sessions = SessionStore()

    async def load(self) -> None:
        """Load + warm every provider; a failure aborts startup loudly."""
        for name in ("stt", "tts", "lm_live"):
            provider = getattr(self, name)
            try:
                await provider.load()
                logger.info("loaded %s (%s)", name, type(provider).__name__)
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(f"{name} failed to load: {exc}") from exc
        await self.heavy.load()
        self.sessions.start_sweeper()

    async def close(self) -> None:
        await self.sessions.stop_sweeper()
        for name in ("stt", "tts", "lm_live"):
            provider = getattr(self, name)
            try:
                await provider.aclose()
            except Exception:  # noqa: BLE001 - shutdown is best-effort
                logger.warning("error closing %s", name, exc_info=True)
        await self.heavy.aclose()
