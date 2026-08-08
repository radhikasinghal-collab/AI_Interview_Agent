"""End-to-end tests of the API contract using the deterministic engine."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.config import settings
from app.curriculum import get_candidates
from app.interview import InterviewEngine
from app.main import app

ANSWER = (
    "I built the retrieval layer with a vector database, chunked the documents to about "
    "500 tokens with overlap, embedded them and tuned top-k against a small eval set. "
    "The main trade-off was recall versus prompt size, so I re-ranked candidates before "
    "sending them to the model and logged every retrieval for debugging."
)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Pin the API tests to the deterministic engine so they never call an LLM."""
    monkeypatch.setattr(main, "engine", InterviewEngine(provider=None))
    return TestClient(app)


def _start(client: TestClient, session_id: str, candidate: dict) -> dict:
    response = client.post("/api/interview", json={"sessionId": session_id, "candidate": candidate})
    assert response.status_code == 200, response.text
    return response.json()


def _reply(client: TestClient, session_id: str, message: str) -> dict:
    response = client.post("/api/interview", json={"sessionId": session_id, "message": message})
    assert response.status_code == 200, response.text
    return response.json()


def test_health_reports_loaded_data(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["mode"] == "deterministic"
    assert body["curriculumDays"] == 31
    assert body["candidates"] == 20


def test_start_returns_welcome_and_not_done(client: TestClient) -> None:
    body = _start(client, "s-start", get_candidates()[0])
    assert body["done"] is False
    assert len(body["reply"]) > 40
    assert body["progress"]["questionsAsked"] == 1


def test_full_interview_meets_coverage_requirements(client: TestClient) -> None:
    candidate = get_candidates()[0]
    body = _start(client, "s-full", candidate)

    turns = 0
    while not body["done"] and turns < settings.max_questions + 5:
        body = _reply(client, "s-full", ANSWER)
        turns += 1

    assert body["done"] is True
    assert body["reply"]
    questions = sum(item["questionsAsked"] for item in body["coverage"])
    assert questions >= settings.min_questions
    assert len(body["coverage"]) >= settings.min_days_covered

    feedback = body["feedback"]
    assert isinstance(feedback["summary"], str) and feedback["summary"]
    for key in ("strengths", "gaps", "next"):
        assert isinstance(feedback[key], list) and feedback[key]
        assert all(isinstance(item, str) and item for item in feedback[key])


def test_finished_progress_matches_coverage(client: TestClient) -> None:
    body = _start(client, "s-days", get_candidates()[0])
    while not body["done"]:
        body = _reply(client, "s-days", "I don't know.")

    covered = [item["day"] for item in body["coverage"]]
    assert body["progress"]["daysCovered"] == covered
    assert "currentDay" not in body["progress"]
    assert "currentTopic" not in body["progress"]


def test_recovery_followup_does_not_assume_an_implementation(client: TestClient) -> None:
    body = _start(client, "s-recovery", get_candidates()[0])
    body = _reply(client, "s-recovery", "I don't know.")
    assert "what did you actually run" not in body["reply"]


def test_sessions_are_isolated(client: TestClient) -> None:
    first, second = get_candidates()[0], get_candidates()[5]
    _start(client, "s-a", first)
    _start(client, "s-b", second)
    a = _reply(client, "s-a", ANSWER)
    b = _reply(client, "s-b", ANSWER)
    assert a["reply"] != b["reply"]
    assert a["progress"]["questionsAsked"] == b["progress"]["questionsAsked"] == 2


def test_weak_answers_trigger_followups_on_same_topic(client: TestClient) -> None:
    body = _start(client, "s-weak", get_candidates()[0])
    first_day = body["progress"]["currentDay"]
    body = _reply(client, "s-weak", "I don't know.")
    assert body["progress"]["currentDay"] == first_day
    assert body["progress"]["questionsAsked"] == 2


def test_finished_interview_replays_final_state(client: TestClient) -> None:
    body = _start(client, "s-replay", get_candidates()[2])
    while not body["done"]:
        body = _reply(client, "s-replay", ANSWER)
    again = _reply(client, "s-replay", "anything")
    assert again["done"] is True
    assert again["feedback"] == body["feedback"]


def test_feedback_and_followups_do_not_repeat_themselves(client: TestClient) -> None:
    body = _start(client, "s-dupes", get_candidates()[0])
    questions = [body["reply"]]
    while not body["done"]:
        body = _reply(client, "s-dupes", "I don't know.")
        questions.append(body["reply"])
    feedback = body["feedback"]
    for key in ("strengths", "gaps", "next"):
        assert len(set(feedback[key])) == len(feedback[key]), feedback[key]
    assert len(set(questions)) == len(questions), "the agent repeated a question verbatim"


def test_unknown_session_is_rejected(client: TestClient) -> None:
    response = client.post("/api/interview", json={"sessionId": "nope", "message": "hi"})
    assert response.status_code == 404


def test_candidate_can_be_referenced_by_id(client: TestClient) -> None:
    body = _start(client, "s-byid", {"member": {"id": "CAND-004"}})
    assert body["done"] is False
    assert body["progress"]["questionsPlanned"] >= settings.min_questions


def test_unknown_candidate_reference_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/interview", json={"sessionId": "s-bad", "candidate": {"member": {"id": "CAND-999"}}}
    )
    assert response.status_code == 422


def test_arbitrary_candidate_payload_is_accepted(client: TestClient) -> None:
    candidate = json.loads(
        json.dumps(
            {
                "member": {"id": "EXT-1", "name": "Jamie", "jobRole": "ML Engineer"},
                "missions": [
                    {"day": 7, "title": "Embeddings Explained", "passed": True, "attempts": 1},
                    {"day": 12, "title": "Prompt Engineering", "skipped": True},
                    {"day": 23, "title": "MCP", "passed": False, "attempts": 2},
                    {"day": 31, "title": "Capstone", "passed": True, "attempts": 1},
                ],
                "signals": {"commitDays": 12},
            }
        )
    )
    body = _start(client, "s-ext", candidate)
    assert body["progress"]["questionsPlanned"] >= settings.min_questions
