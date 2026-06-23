"""Tests for the in-memory session store (add/get/remove + TTL eviction)."""
from __future__ import annotations

import time

from osint.questions.schema import Question
from osint.session.session import new_session
from osint.session.store import SessionStore


def _session():
    return new_session((Question("q1", "Q?", "coding", "easy"),))


def test_add_get_remove() -> None:
    store = SessionStore()
    session = _session()
    store.add(session)
    assert store.get(session.id) is session
    assert store.get("missing") is None
    assert store.get(None) is None
    store.remove(session.id)
    assert store.get(session.id) is None


def test_evict_expired_drops_old_sessions() -> None:
    store = SessionStore(ttl=10)
    fresh = _session()
    stale = _session()
    stale.created_at = time.time() - 999  # well past the TTL
    store.add(fresh)
    store.add(stale)

    store._evict_expired()

    assert store.get(fresh.id) is fresh
    assert store.get(stale.id) is None
