"""REST routes: start an interview (upload + question-gen) and fetch the grade."""
from __future__ import annotations

import logging

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from osint import config
from osint.ingest.extract import EmptyDocument, UnsupportedDocument, extract_resume, normalize_text
from osint.questions.generate import generate_questions
from osint.server.schemas import public_question, role_summary
from osint.session.session import new_session

logger = logging.getLogger("osint.server.routes")

router = APIRouter()


async def _read_capped(upload: UploadFile, limit: int) -> bytes:
    """Read an upload in chunks, rejecting anything over ``limit`` bytes (413)."""
    chunks: list[bytes] = []
    total = 0
    while chunk := await upload.read(1 << 20):
        total += len(chunk)
        if total > limit:
            raise HTTPException(
                status_code=413,
                detail=f"Resume too large (max {limit // (1024 * 1024)} MB).",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.post("/start")
async def start(
    request: Request,
    resume: UploadFile = File(...),
    job_description: str = Form(...),
    notes: str = Form(""),
) -> dict:
    """Ingest the resume + JD, generate questions, and open a session."""
    data = await _read_capped(resume, config.MAX_UPLOAD_BYTES)
    try:
        resume_text = extract_resume(resume.filename or "", data)
    except UnsupportedDocument as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except EmptyDocument as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    jd = normalize_text(job_description, config.JD_CHAR_BUDGET)
    if not jd.strip():
        raise HTTPException(status_code=422, detail="A job description is required.")
    notes_text = normalize_text(notes, config.NOTES_CHAR_BUDGET)

    runtime = request.app.state.runtime
    questions = await generate_questions(runtime.heavy, resume_text, jd, notes_text)

    session = new_session(questions, role_summary=role_summary(jd))
    runtime.sessions.add(session)
    logger.info("started session %s with %d questions", session.id, len(questions))

    return {
        "session_id": session.id,
        "questions": [public_question(q) for q in questions],
    }


@router.get("/result/{session_id}")
async def result(session_id: str, request: Request) -> dict:
    """Return the grade once ready, else a status the client can poll."""
    session = request.app.state.runtime.sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown or expired session.")
    if session.grade is not None:
        return {"status": "done", "grade": session.grade}
    if session.grading or session.ended:
        return {"status": "grading"}
    return {"status": "in_progress"}
