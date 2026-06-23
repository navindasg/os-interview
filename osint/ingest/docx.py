"""DOCX text extraction (python-docx, lazy-imported)."""
from __future__ import annotations

from io import BytesIO


def extract_docx(data: bytes) -> str:
    """Extract paragraph + table text from DOCX bytes."""
    import docx  # python-docx

    document = docx.Document(BytesIO(data))
    parts = [para.text for para in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" \t".join(cell.text for cell in row.cells))
    return "\n".join(part for part in parts if part.strip())
