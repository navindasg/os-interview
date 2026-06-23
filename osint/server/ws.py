"""Session-aware pipeline factory for the interview WebSocket.

Given the app (with its loaded runtime), returns the ``make_pipeline(emit,
session_id)`` callable osvoice's transport expects, building an
:class:`InterviewPipeline` bound to the looked-up session.
"""
from __future__ import annotations

import logging

from osint.interview.pipeline import InterviewPipeline

logger = logging.getLogger("osint.server.ws")


def interview_pipeline_factory(app):
    """Build the per-connection pipeline factory from the app's runtime."""
    runtime = app.state.runtime
    metrics = getattr(app.state, "metrics", False)

    def make_pipeline(emit, session_id: str | None = None):
        session = runtime.sessions.get(session_id)
        if session is None:
            # The /ws endpoint guards against this, but stay defensive.
            raise RuntimeError(f"no session for id {session_id!r}")
        return InterviewPipeline(
            stt=runtime.stt,
            lm=runtime.lm_live,
            tts=runtime.tts,
            emit=emit,
            session=session,
            heavy=runtime.heavy,
            registry=runtime.tools,
            metrics=metrics,
        )

    return make_pipeline
