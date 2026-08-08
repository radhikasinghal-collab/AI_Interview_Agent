"""Unit tests for planning, LLM-driven turns and LLM failure fallback."""

from __future__ import annotations

from typing import Any

import pytest

from app.config import settings
from app.curriculum import find_candidate, get_curriculum
from app.interview import InterviewEngine
from app.llm import LLMError
from app.planner import STRENGTH, build_plan, profile_brief


@pytest.fixture
def curriculum():
    return get_curriculum()


def test_plan_covers_minimum_questions_and_days(curriculum) -> None:
    for candidate_id in ("CAND-001", "CAND-006", "CAND-011", "CAND-020"):
        plan = build_plan(find_candidate(candidate_id), curriculum)
        assert len(plan) >= settings.min_questions
        assert len({slot.day for slot in plan}) >= settings.min_days_covered


def test_plan_opens_on_a_strength(curriculum) -> None:
    plan = build_plan(find_candidate("CAND-001"), curriculum)
    assert plan[0].focus == STRENGTH


def test_plan_enriches_topics_from_curriculum(curriculum) -> None:
    plan = build_plan(find_candidate("CAND-003"), curriculum)
    assert any(slot.objectives for slot in plan)
    assert any(slot.module for slot in plan)


def test_plan_repeats_topics_at_deeper_angle_for_thin_profiles(curriculum) -> None:
    thin = {
        "member": {"id": "T-1", "name": "Thin"},
        "missions": [
            {"day": 7, "title": "Embeddings Explained", "passed": True, "attempts": 1},
            {"day": 8, "title": "Vector Databases Overview", "skipped": True},
            {"day": 16, "title": "Chatbot Backend", "passed": True, "attempts": 2},
            {"day": 31, "title": "Capstone", "passed": True, "attempts": 1},
        ],
    }
    plan = build_plan(thin, curriculum)
    assert len(plan) >= settings.min_questions
    assert max(slot.depth for slot in plan) >= 1


def test_profile_brief_mentions_skipped_and_retried_missions(curriculum) -> None:
    brief = profile_brief(find_candidate("CAND-001"), curriculum)
    assert "skipped this mission entirely" in brief
    assert "attempts" in brief


class ScriptedProvider:
    """Minimal stand-in for the OpenAI provider."""

    name = "openai"

    def __init__(self, decisions: list[str] | None = None) -> None:
        self.decisions = decisions or []
        self.calls: list[list[dict[str, str]]] = []

    def complete_json(self, system: str, messages: list[dict[str, str]]) -> dict[str, Any]:
        self.calls.append(messages)
        if "post-interview feedback" in system:
            return {
                "summary": "Solid grasp of retrieval, thinner on deployment.",
                "strengths": ["Explained chunking trade-offs concretely"],
                "gaps": ["Could not describe rollback strategy"],
                "next": ["Practise a deployment dry run"],
            }
        if len(self.calls) == 1:
            return {"reply": "Hi Sarah — let's start with your capstone."}
        decision = self.decisions.pop(0) if self.decisions else "advance"
        return {
            "assessment": {"score": 4, "verdict": "strong", "notes": "clear and specific"},
            "decision": decision,
            "reply": f"Understood. Next question ({decision}).",
        }


class BrokenProvider:
    name = "openai"

    def complete_json(self, system: str, messages: list[dict[str, str]]) -> dict[str, Any]:
        raise LLMError("boom")


def _run(engine: InterviewEngine, candidate: dict):
    session = engine.start("unit", candidate)
    guard = 0
    while not session.done and guard < settings.max_questions + 5:
        session = engine.turn(session, "A detailed answer about embeddings and retrieval design.")
        guard += 1
    return session


def test_llm_backed_interview_uses_model_replies(curriculum) -> None:
    provider = ScriptedProvider()
    engine = InterviewEngine(provider=provider, curriculum=curriculum)
    session = _run(engine, find_candidate("CAND-001"))
    assert session.done
    assert session.transcript[0]["content"].startswith("Hi Sarah")
    assert session.feedback["summary"].startswith("Solid grasp")
    assert len(session.assessments) >= settings.min_questions


def test_followup_budget_is_enforced(curriculum) -> None:
    provider = ScriptedProvider(decisions=["followup"] * 12)
    engine = InterviewEngine(provider=provider, curriculum=curriculum)
    session = _run(engine, find_candidate("CAND-001"))
    per_day = {}
    for assessment in session.assessments:
        per_day[assessment.day] = per_day.get(assessment.day, 0) + 1
    assert max(per_day.values()) <= settings.max_followups_per_topic + 1
    assert session.questions_asked <= settings.max_questions


def test_llm_failure_falls_back_to_deterministic_engine(curriculum) -> None:
    engine = InterviewEngine(provider=BrokenProvider(), curriculum=curriculum)
    session = _run(engine, find_candidate("CAND-002"))
    assert session.done
    assert session.feedback["summary"]
    assert len(session.assessments) >= settings.min_questions
