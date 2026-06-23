"""Tests for resume/JD ingestion: dispatch, normalization, error paths."""
from __future__ import annotations

from io import BytesIO

import pytest

from osint.ingest.extract import (
    EmptyDocument,
    UnsupportedDocument,
    extract_resume,
    normalize_text,
)
from osint.ingest.normalize import normalize


def test_normalize_collapses_blank_lines_and_clamps() -> None:
    text = "a\n\n\n\nb   \nc" + "\n" + "x" * 100
    out = normalize(text, budget=20)
    assert "\n\n\n" not in out
    assert out.endswith("[truncated]")
    assert len(out) <= 20 + len("\n…[truncated]")


def test_extract_txt_resume() -> None:
    out = extract_resume("cv.txt", b"Jane Doe\nSenior Engineer")
    assert "Jane Doe" in out
    assert "Senior Engineer" in out


def test_extract_unsupported_type_raises() -> None:
    with pytest.raises(UnsupportedDocument):
        extract_resume("cv.rtf", b"whatever")
    with pytest.raises(UnsupportedDocument):
        extract_resume("cv.doc", b"legacy")


def test_extract_empty_resume_raises() -> None:
    with pytest.raises(EmptyDocument):
        extract_resume("cv.txt", b"   \n\n  ")


def test_extract_docx_roundtrip() -> None:
    docx = pytest.importorskip("docx")  # python-docx
    document = docx.Document()
    document.add_paragraph("Alice Engineer")
    document.add_paragraph("Built distributed systems at scale.")
    buffer = BytesIO()
    document.save(buffer)

    out = extract_resume("resume.docx", buffer.getvalue())
    assert "Alice Engineer" in out
    assert "distributed systems" in out


def test_normalize_text_helper() -> None:
    assert normalize_text("  hello\r\nworld  ", 100) == "hello\nworld"


def test_corrupt_pdf_raises_empty_not_500() -> None:
    with pytest.raises(EmptyDocument):
        extract_resume("cv.pdf", b"this is definitely not a pdf")


def test_corrupt_docx_raises_empty_not_500() -> None:
    with pytest.raises(EmptyDocument):
        extract_resume("cv.docx", b"this is not a zip archive")
