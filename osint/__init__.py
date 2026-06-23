"""os-int: a local voice interview bot built on the osvoice pipeline.

The package layers an interview product on top of osvoice: resume/JD ingestion,
heavy-model question generation, a deterministic-compaction interview pipeline,
tool calling (end the call, search a coding problem), and heavy-model grading.
Everything that touches Ollama/MLX is isolated behind lazy imports so the
deterministic core stays unit-testable without hardware.
"""
from __future__ import annotations

__version__ = "0.1.0"
