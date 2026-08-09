"""FastAPI application exposing the AI Interview Agent."""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.curriculum import find_candidate, get_candidates, get_curriculum
from app.interview import InterviewEngine, InterviewSession
from app.llm import build_provider
from app.schemas import (
    Feedback,
    InterviewProgress,
    InterviewRequest,
    InterviewResponse,
    TopicCoverage,
)
from app.sessions import SessionStore

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(
    title="AI Interview Agent",
    version="1.0.0",
    description="Conducts adaptive, multi-turn technical interviews from a candidate's "
    "AI-cohort learning journey.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

engine = InterviewEngine(provider=build_provider())
store = SessionStore()


def _resolve_candidate(payload: InterviewRequest) -> dict:
    candidate = payload.candidate.model_dump(exclude_none=True) if payload.candidate else {}
    if not candidate.get("missions"):
        candidate_id = candidate.get("member", {}).get("id")
        known = find_candidate(candidate_id) if candidate_id else None
        if known is None:
            raise HTTPException(
                status_code=422,
                detail="candidate has no missions; supply a mission history or a known "
                "member.id from candidates.json",
            )
        return known
    return candidate


def _to_response(session: InterviewSession) -> InterviewResponse:
    feedback = Feedback(**session.feedback) if session.done and session.feedback else None
    current = None if session.done else session.current_slot
    return InterviewResponse(
        reply=session.pending_question,
        done=session.done,
        progress=InterviewProgress(
            questionsAsked=session.questions_asked,
            questionsPlanned=len(session.plan),
            daysCovered=session.days_covered,
            currentDay=current.day if current else None,
            currentTopic=current.title if current else None,
        ),
        coverage=[TopicCoverage(**item) for item in session.coverage()],
        feedback=feedback,
    )


@app.post("/api/interview", response_model=InterviewResponse, response_model_exclude_none=True)
def interview(payload: InterviewRequest) -> InterviewResponse:
    """Start an interview (``candidate`` present) or take the next turn (``message``)."""
    if payload.candidate is not None:
        candidate = _resolve_candidate(payload)
        session = engine.start(payload.sessionId, candidate)
        store.put(session)
        return _to_response(session)

    session = store.get(payload.sessionId)
    if session is None:
        raise HTTPException(
            status_code=404,
            detail=f"unknown sessionId '{payload.sessionId}'; send a candidate object to "
            "start an interview",
        )
    if session.done:
        return _to_response(session)
    if payload.message is None or not payload.message.strip():
        raise HTTPException(status_code=422, detail="message must be a non-empty string")

    session = engine.turn(session, payload.message.strip())
    store.put(session)
    return _to_response(session)


@app.get("/api/candidates")
def candidates() -> dict:
    """Candidate profiles bundled with the challenge, for the demo UI."""
    return {
        "candidates": [
            {
                **candidate["member"],
                "missionCount": len(candidate.get("missions", [])),
            }
            for candidate in get_candidates()
        ]
    }


@app.get("/api/candidates/{candidate_id}")
def candidate_detail(candidate_id: str) -> dict:
    candidate = find_candidate(candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail=f"unknown candidate '{candidate_id}'")
    return candidate


@app.get("/api/health")
def health() -> dict:
    curriculum = get_curriculum()
    return {
        "status": "ok",
        "mode": engine.mode,
        "model": settings.openai_model if settings.llm_enabled else None,
        "curriculumDays": len(curriculum.days),
        "candidates": len(get_candidates()),
        "activeSessions": len(store),
    }


if settings.frontend_dir.is_dir():
    app.mount("/ui", StaticFiles(directory=settings.frontend_dir, html=True), name="ui")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(settings.frontend_dir / "index.html")
