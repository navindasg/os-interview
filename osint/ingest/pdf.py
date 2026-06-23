"""PDF text extraction (pypdf, lazy-imported)."""
from __future__ import annotations

from io import BytesIO


def extract_pdf(data: bytes) -> str:
    """Extract text from PDF bytes; returns '' for image-only/empty PDFs."""
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n".join(pages)
