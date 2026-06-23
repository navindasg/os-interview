"""Dispatch a resume file (by extension) to the right extractor + normalize.

Supports PDF, DOCX, and plain text/markdown. Raises :class:`UnsupportedDocument`
for unknown types and :class:`EmptyDocument` when no text could be extracted
(e.g. a scanned, image-only PDF) so the server can return a clear 422.
"""
from __future__ import annotations

from pathlib import Path

from osint import config
from osint.ingest.docx import extract_docx
from osint.ingest.normalize import normalize
from osint.ingest.pdf import extract_pdf


class IngestError(Exception):
    """Base class for ingestion failures."""


class UnsupportedDocument(IngestError):
    """The uploaded file type is not supported."""


class EmptyDocument(IngestError):
    """The file parsed but yielded no usable text."""


_TEXT_SUFFIXES = {".txt", ".md", ".markdown"}


def extract_resume(filename: str, data: bytes, *, budget: int = config.RESUME_CHAR_BUDGET) -> str:
    """Extract + normalize resume text from an uploaded file's bytes."""
    suffix = Path(filename or "").suffix.lower()
    try:
        if suffix == ".pdf":
            raw = extract_pdf(data)
        elif suffix == ".docx":
            raw = extract_docx(data)
        elif suffix in _TEXT_SUFFIXES:
            raw = data.decode("utf-8", errors="ignore")
        else:
            raw = _reject(suffix)
    except (UnsupportedDocument, EmptyDocument):
        raise
    except Exception as exc:  # noqa: BLE001 - corrupt/encrypted file -> clear 422, not a 500
        raise EmptyDocument(
            "The resume file could not be parsed — it may be corrupt, encrypted, "
            "or not a real PDF/DOCX. Please re-export and try again."
        ) from exc

    text = normalize(raw, budget)
    if not text.strip():
        raise EmptyDocument(
            "No text could be read from the resume — it may be a scanned image. "
            "Please upload a text-based PDF/.docx or paste the text."
        )
    return text


def _reject(suffix: str) -> "str":
    """Raise UnsupportedDocument for a non-text resume type (never returns)."""
    if suffix == ".doc":
        raise UnsupportedDocument(
            "Legacy .doc files aren't supported; please upload a PDF or .docx."
        )
    raise UnsupportedDocument(
        f"Unsupported resume type '{suffix or 'unknown'}'; upload a PDF, .docx, or .txt."
    )


def normalize_text(text: str, budget: int) -> str:
    """Normalize already-plain text (job description / notes)."""
    return normalize(text or "", budget)
