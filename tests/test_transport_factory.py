"""Tests for the session-aware pipeline factory dispatch in osvoice.transport_ws."""
from __future__ import annotations

import pytest

from osvoice.transport_ws import _build_pipeline


def _emit(_event):  # placeholder emit callable
    return None


def test_single_arg_factory_called_without_session() -> None:
    def factory(emit):
        return ("one-arg", emit)

    result = _build_pipeline(factory, _emit, "sid")
    assert result[0] == "one-arg"


def test_two_arg_factory_receives_session_id() -> None:
    captured = {}

    def factory(emit, session_id=None):
        captured["sid"] = session_id
        return "two-arg"

    assert _build_pipeline(factory, _emit, "sid123") == "two-arg"
    assert captured["sid"] == "sid123"


def test_internal_typeerror_is_not_masked() -> None:
    # A real TypeError inside a session-aware factory must propagate, not trigger
    # a spurious single-arg retry that hides it.
    def factory(emit, session_id=None):
        raise TypeError("genuine bug inside factory")

    with pytest.raises(TypeError, match="genuine bug"):
        _build_pipeline(factory, _emit, "sid")
