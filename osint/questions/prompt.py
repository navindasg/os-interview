"""Prompt builder for heavy-model question generation (pure string assembly)."""
from __future__ import annotations

from typing import Final

_SYSTEM: Final = """\
You are a senior technical interviewer designing a focused, in-depth interview \
for ONE candidate and ONE role. Produce questions that probe the overlap and the \
gaps between the candidate's resume and the target role.

Rules:
- Each question must be answerable in a 2-4 minute SPOKEN response.
- Prefer specific, evidence-seeking questions over generic ones; reference the \
candidate's actual experience where possible.
- Cover a mix of focus areas and difficulties.
- For each question give a short rubric and 2-5 concrete expected signals.

Return ONLY a JSON object of EXACTLY this shape (no markdown, no commentary):
{
  "questions": [
    {
      "text": "the interview question",
      "focus_area": "<one of: resume_deep_dive, system_design, coding, behavioral, domain_knowledge, role_fit>",
      "difficulty": "<one of: easy, medium, hard>",
      "rubric": "what a strong answer demonstrates",
      "expected_signals": ["signal 1", "signal 2"]
    }
  ]
}"""


def build_question_prompt(
    resume: str, job_description: str, notes: str, count: int
) -> tuple[str, str]:
    """Return (system, user) prompts for generating ``count`` questions."""
    notes_block = notes.strip() or "(none)"
    user = (
        f"RESUME:\n{resume.strip()}\n\n"
        f"JOB DESCRIPTION:\n{job_description.strip()}\n\n"
        f"INTERVIEWER NOTES:\n{notes_block}\n\n"
        f"Generate exactly {count} interview questions as JSON."
    )
    return _SYSTEM, user
