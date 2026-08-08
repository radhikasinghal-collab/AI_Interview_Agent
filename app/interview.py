"""The interview state machine.

An interview is a sequence of planned topic slots (see :mod:`app.planner`). Each
turn the agent scores the candidate's latest answer and decides whether to press
further on the current topic or advance to the next one, until the coverage
requirements are met. Both decisions come from the LLM when one is configured,
and from deterministic heuristics otherwise.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

from app.config import Settings, settings
from app.curriculum import Curriculum, get_curriculum
from app.llm import LLMError, LLMProvider
from app.planner import (
    FAILED,
    SKIPPED,
    STRENGTH,
    STRUGGLE,
    TopicSlot,
    build_plan,
    profile_brief,
    topic_brief,
)
from app.prompts import FEEDBACK_SYSTEM, INTERVIEWER_SYSTEM, TURN_INSTRUCTIONS

logger = logging.getLogger(__name__)

_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "into",
    "your",
    "have",
    "was",
    "were",
    "they",
    "then",
    "when",
    "what",
    "how",
    "why",
    "you",
    "our",
    "are",
    "but",
    "not",
    "can",
    "did",
    "does",
    "use",
    "used",
    "using",
    "about",
    "would",
    "could",
    "there",
    "their",
}

_VERDICT_SCORES = {"strong": 5, "adequate": 3, "shaky": 2, "missing": 0}


@dataclass
class Assessment:
    day: int
    title: str
    question: str
    answer: str
    score: int
    verdict: str
    notes: str


@dataclass
class InterviewSession:
    session_id: str
    candidate: dict
    plan: list[TopicSlot]
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    slot_index: int = 0
    followups_used: int = 0
    questions_asked: int = 0
    done: bool = False
    transcript: list[dict[str, str]] = field(default_factory=list)
    assessments: list[Assessment] = field(default_factory=list)
    pending_question: str = ""
    feedback: dict[str, Any] | None = None

    @property
    def current_slot(self) -> TopicSlot | None:
        if self.slot_index < len(self.plan):
            return self.plan[self.slot_index]
        return None

    @property
    def days_covered(self) -> list[int]:
        """Days the candidate has already been asked about, answered or not."""
        days = {assessment.day for assessment in self.assessments}
        asked_slot = None if self.done else self.current_slot
        if asked_slot is not None and self.pending_question:
            days.add(asked_slot.day)
        return sorted(days)

    def coverage(self) -> list[dict[str, Any]]:
        buckets: dict[int, dict[str, Any]] = {}
        for assessment in self.assessments:
            bucket = buckets.setdefault(
                assessment.day,
                {
                    "day": assessment.day,
                    "title": assessment.title,
                    "questionsAsked": 0,
                    "scores": [],
                },
            )
            bucket["questionsAsked"] += 1
            bucket["scores"].append(assessment.score)
        result = []
        for day in sorted(buckets):
            bucket = buckets[day]
            scores = bucket.pop("scores")
            bucket["score"] = round(sum(scores) / len(scores), 2) if scores else None
            result.append(bucket)
        return result


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[a-z][a-z0-9+#.-]{2,}", text.lower())
    return {word for word in words if word not in _STOPWORDS}


def _heuristic_assessment(slot: TopicSlot, answer: str) -> tuple[int, str, str]:
    """Score an answer without an LLM: length plus topical keyword overlap."""
    stripped = answer.strip()
    if not stripped:
        return 0, "missing", "no answer provided"
    words = len(stripped.split())
    topic_terms = _keywords(" ".join((slot.title, *slot.objectives, *slot.tools)))
    overlap = len(_keywords(stripped) & topic_terms)
    if words < 8 or re.fullmatch(r"(?i)(i don'?t know|no idea|not sure)\.?", stripped):
        return 1, "missing", "answer was essentially a non-answer"
    if words < 25 and overlap < 2:
        return 2, "shaky", "short answer with little topical detail"
    if overlap >= 4 and words >= 45:
        return 4, "strong", f"covered {overlap} relevant concepts in depth"
    if overlap >= 2:
        return 3, "adequate", f"touched {overlap} relevant concepts but stayed high level"
    return 2, "shaky", "answer did not connect to the topic's objectives"


def _best_per_day(assessments: list[Assessment], reverse: bool) -> list[Assessment]:
    """One representative assessment per day, ordered by score."""
    chosen: dict[int, Assessment] = {}
    for assessment in assessments:
        current = chosen.get(assessment.day)
        if current is None or (
            assessment.score > current.score if reverse else assessment.score < current.score
        ):
            chosen[assessment.day] = assessment
    return sorted(chosen.values(), key=lambda a: a.score, reverse=reverse)


_FOLLOWUP_TEMPLATES = (
    "Let's stay on {subject} a moment. Walk me through the concrete mechanics of "
    '"{objective}" in your own implementation — what did you actually run?',
    "Still on {subject}: using {tool}, what breaks first as the input volume grows "
    "tenfold, and how would you detect it before a user does?",
)

# Used when the candidate said nothing usable: rebuild from first principles instead of
# probing an implementation they just told us they do not have.
_RECOVERY_TEMPLATES = (
    "That's fair — let's build it up from scratch instead. In plain terms, what is "
    "{subject} for, and where would {tool} fit in?",
    "No problem. If you had to pick {subject} up next week, what would you try first to "
    '"{objective}", and how would you know it worked?',
)


def _heuristic_question(
    slot: TopicSlot,
    candidate_name: str,
    is_followup: bool,
    followup_index: int = 0,
    verdict: str = "",
) -> str:
    subject = slot.title
    objective = (
        slot.objectives[min(slot.depth, len(slot.objectives) - 1)] if slot.objectives else subject
    )
    tool = slot.tools[0] if slot.tools else "the tools you used"
    if is_followup:
        templates = _RECOVERY_TEMPLATES if verdict == "missing" else _FOLLOWUP_TEMPLATES
        template = templates[followup_index % len(templates)]
        return template.format(subject=subject, objective=objective.lower(), tool=tool)
    if slot.focus == STRENGTH:
        return (
            f"On day {slot.day} you worked through {subject}. Describe what you built "
            f"and the single design decision you'd defend hardest — especially the part "
            f"where you had to {objective.lower()}."
        )
    if slot.focus == STRUGGLE:
        return (
            f"{subject} (day {slot.day}) took you a few attempts. What was the specific "
            f"thing that wasn't clicking, and how do you reason about it now with {tool}?"
        )
    if slot.focus == FAILED:
        return (
            f"Let's talk about {subject} from day {slot.day}. Explain how you'd approach "
            f'"{objective.lower()}" today, and where you expect to be uncertain.'
        )
    if slot.focus == SKIPPED:
        return (
            f"You skipped {subject} on day {slot.day}. Even without doing the mission, "
            f'how would you reason about "{objective.lower()}" using what you learned '
            f"elsewhere in the cohort?"
        )
    return f"Tell me about your work on {subject} (day {slot.day}), {candidate_name}."


class InterviewEngine:
    def __init__(
        self,
        provider: LLMProvider | None = None,
        curriculum: Curriculum | None = None,
        config: Settings | None = None,
    ) -> None:
        self._provider = provider
        self._curriculum = curriculum or get_curriculum()
        self._config = config or settings

    @property
    def mode(self) -> str:
        return self._provider.name if self._provider else "deterministic"

    # ---------------------------------------------------------------- start

    def start(self, session_id: str, candidate: dict) -> InterviewSession:
        plan = build_plan(candidate, self._curriculum)
        session = InterviewSession(session_id=session_id, candidate=candidate, plan=plan)
        name = candidate.get("member", {}).get("name", "there")
        role = candidate.get("member", {}).get("jobRole", "engineer")
        slot = session.current_slot
        if slot is None:
            session.done = True
            session.pending_question = ""
            return session

        opening = self._llm_opening(session) or (
            f"Hi {name}, thanks for making the time. I'm your interviewer today — we'll "
            f"spend about {len(plan)} questions on the systems you built during the "
            f"cohort, and I'll go deeper wherever it gets interesting for a "
            f"{role.lower()}. " + _heuristic_question(slot, name, is_followup=False)
        )
        session.pending_question = opening
        session.questions_asked = 1
        session.transcript.append({"role": "interviewer", "content": opening})
        return session

    # ----------------------------------------------------------------- turn

    def turn(self, session: InterviewSession, message: str) -> InterviewSession:
        slot = session.current_slot
        session.transcript.append({"role": "candidate", "content": message})

        if slot is None:
            session.done = True
            return session

        outcome = self._evaluate(session, slot, message)
        session.assessments.append(
            Assessment(
                day=slot.day,
                title=slot.title,
                question=session.pending_question,
                answer=message,
                score=outcome["score"],
                verdict=outcome["verdict"],
                notes=outcome["notes"],
            )
        )

        followup = outcome["decision"] == "followup" and self._followups_allowed(session)
        if followup:
            session.followups_used += 1
        else:
            session.slot_index += 1
            session.followups_used = 0

        if self._is_complete(session):
            session.done = True
            session.feedback = self.build_feedback(session)
            closing = "Interview completed. Thanks for walking me through your work."
            session.pending_question = closing
            session.transcript.append({"role": "interviewer", "content": closing})
            session.updated_at = time.time()
            return session

        next_slot = session.current_slot
        assert next_slot is not None  # guaranteed by _is_complete
        reply = outcome.get("reply") or ""
        if not reply:
            name = session.candidate.get("member", {}).get("name", "")
            reply = _heuristic_question(
                next_slot,
                name,
                is_followup=followup,
                followup_index=max(session.followups_used - 1, 0),
                verdict=outcome["verdict"],
            )
        session.pending_question = reply
        session.questions_asked += 1
        session.transcript.append({"role": "interviewer", "content": reply})
        session.updated_at = time.time()
        return session

    # ------------------------------------------------------------ decisions

    def _followups_allowed(self, session: InterviewSession) -> bool:
        if session.followups_used >= self._config.max_followups_per_topic:
            return False
        return session.questions_asked < self._config.max_questions

    def _is_complete(self, session: InterviewSession) -> bool:
        enough_questions = len(session.assessments) >= self._config.min_questions
        enough_days = len({a.day for a in session.assessments}) >= self._config.min_days_covered
        if session.questions_asked >= self._config.max_questions:
            return True
        if session.current_slot is None:
            return True
        return enough_questions and enough_days and session.slot_index >= len(session.plan)

    # ------------------------------------------------------------------ LLM

    def _transcript_messages(self, session: InterviewSession) -> list[dict[str, str]]:
        return [
            {
                "role": "assistant" if turn["role"] == "interviewer" else "user",
                "content": turn["content"],
            }
            for turn in session.transcript
        ]

    def _llm_opening(self, session: InterviewSession) -> str | None:
        if self._provider is None:
            return None
        slot = session.current_slot
        if slot is None:
            return None
        context = (
            f"{profile_brief(session.candidate, self._curriculum)}\n\n"
            f"Planned topics: {len(session.plan)} questions across days "
            f"{sorted({s.day for s in session.plan})}.\n\n"
            f"First topic:\n{topic_brief(slot)}\n\n"
            "Open the interview: greet the candidate by first name in one sentence, "
            "state that you'll explore what they built during the cohort, then ask "
            "your first question about the topic above.\n\n"
            'Return JSON: {"reply": "<greeting + first question>"}'
        )
        try:
            data = self._provider.complete_json(
                INTERVIEWER_SYSTEM, [{"role": "user", "content": context}]
            )
        except LLMError as exc:
            logger.warning("LLM opening failed, using deterministic opening: %s", exc)
            return None
        reply = str(data.get("reply") or "").strip()
        return reply or None

    def _evaluate(self, session: InterviewSession, slot: TopicSlot, message: str) -> dict[str, Any]:
        heuristic_score, heuristic_verdict, heuristic_notes = _heuristic_assessment(slot, message)
        remaining_followups = max(0, self._config.max_followups_per_topic - session.followups_used)
        heuristic_decision = (
            "followup" if heuristic_score <= 2 and remaining_followups > 0 else "advance"
        )
        fallback = {
            "score": heuristic_score,
            "verdict": heuristic_verdict,
            "notes": heuristic_notes,
            "decision": heuristic_decision,
            "reply": "",
        }
        if self._provider is None:
            return fallback

        next_slot = (
            slot
            if heuristic_decision == "followup"
            else (
                session.plan[session.slot_index + 1]
                if session.slot_index + 1 < len(session.plan)
                else None
            )
        )
        context_parts = [
            profile_brief(session.candidate, self._curriculum),
            "",
            f"CURRENT TOPIC (the answer you are grading):\n{topic_brief(slot)}",
        ]
        if next_slot is not None and next_slot is not slot:
            context_parts.append(
                f"\nNEXT PLANNED TOPIC (if you advance):\n{topic_brief(next_slot)}"
            )
        else:
            context_parts.append("\nNEXT PLANNED TOPIC: none left — advancing ends the interview.")
        context_parts.extend(
            [
                "",
                f"Questions asked so far: {session.questions_asked} "
                f"(minimum {self._config.min_questions}, hard cap {self._config.max_questions}).",
                f"Follow-up budget left on this topic: {remaining_followups}.",
                f"Days covered so far: {sorted({a.day for a in session.assessments})} "
                f"(minimum {self._config.min_days_covered} distinct days).",
                "",
                TURN_INSTRUCTIONS,
            ]
        )
        messages = [
            *self._transcript_messages(session),
            {"role": "user", "content": "\n".join(context_parts)},
        ]
        try:
            data = self._provider.complete_json(INTERVIEWER_SYSTEM, messages)
        except LLMError as exc:
            logger.warning("LLM turn failed, using heuristic turn: %s", exc)
            return fallback

        assessment = data.get("assessment") if isinstance(data.get("assessment"), dict) else {}
        verdict = str(assessment.get("verdict") or heuristic_verdict).lower()
        if verdict not in _VERDICT_SCORES:
            verdict = heuristic_verdict
        try:
            score = int(assessment.get("score", _VERDICT_SCORES[verdict]))
        except (TypeError, ValueError):
            score = _VERDICT_SCORES[verdict]
        decision = str(data.get("decision") or heuristic_decision).lower()
        if decision not in {"followup", "advance"}:
            decision = heuristic_decision
        if decision == "followup" and remaining_followups == 0:
            decision = "advance"
        return {
            "score": max(0, min(5, score)),
            "verdict": verdict,
            "notes": str(assessment.get("notes") or heuristic_notes),
            "decision": decision,
            "reply": str(data.get("reply") or "").strip(),
        }

    # ------------------------------------------------------------- feedback

    def build_feedback(self, session: InterviewSession) -> dict[str, Any]:
        llm_feedback = self._llm_feedback(session)
        if llm_feedback is not None:
            return llm_feedback
        return self._heuristic_feedback(session)

    def _llm_feedback(self, session: InterviewSession) -> dict[str, Any] | None:
        if self._provider is None:
            return None
        evidence = "\n".join(
            f"- Day {a.day} {a.title}: verdict={a.verdict} score={a.score}/5 — {a.notes}"
            for a in session.assessments
        )
        context = (
            f"{profile_brief(session.candidate, self._curriculum)}\n\n"
            f"Your private notes from the interview:\n{evidence}\n\n"
            "Full transcript follows in the conversation above. Write the feedback now."
        )
        messages = [
            *self._transcript_messages(session),
            {"role": "user", "content": context},
        ]
        try:
            data = self._provider.complete_json(FEEDBACK_SYSTEM, messages)
        except LLMError as exc:
            logger.warning("LLM feedback failed, using heuristic feedback: %s", exc)
            return None

        def _items(key: str) -> list[str]:
            raw = data.get(key)
            if isinstance(raw, list):
                return [str(item).strip() for item in raw if str(item).strip()]
            return []

        summary = str(data.get("summary") or "").strip()
        strengths, gaps, next_steps = _items("strengths"), _items("gaps"), _items("next")
        if not summary or not (strengths or gaps or next_steps):
            return None
        heuristic = self._heuristic_feedback(session)
        return {
            "summary": summary,
            "strengths": strengths or heuristic["strengths"],
            "gaps": gaps or heuristic["gaps"],
            "next": next_steps or heuristic["next"],
        }

    def _heuristic_feedback(self, session: InterviewSession) -> dict[str, Any]:
        name = session.candidate.get("member", {}).get("name", "The candidate")
        scored = session.assessments
        average = round(sum(a.score for a in scored) / len(scored), 2) if scored else 0.0
        strong = [a for a in scored if a.score >= 4]
        weak = [a for a in scored if a.score <= 2]
        days = sorted({a.day for a in scored})

        summary = (
            f"{name} completed a {len(scored)}-question interview covering "
            f"{len(days)} curriculum days (days {', '.join(map(str, days))}) with an "
            f"average answer score of {average}/5. "
            + (
                f"Answers were strongest on {strong[0].title.lower()}"
                if strong
                else "No single topic stood out as clearly strong"
            )
            + (
                f" and thinnest on {weak[0].title.lower()}."
                if weak
                else ", and no topic collapsed outright."
            )
        )
        best_per_day = _best_per_day(strong, reverse=True)
        worst_per_day = _best_per_day(weak, reverse=False)
        strengths = [f"Day {a.day} {a.title}: {a.notes}" for a in best_per_day[:4]] or [
            "Completed the full interview and engaged with every topic asked."
        ]
        gaps = [f"Day {a.day} {a.title}: {a.notes}" for a in worst_per_day[:4]] or [
            "No major gaps surfaced; push into deeper production scenarios next time."
        ]
        next_steps = [
            f"Rebuild the day {a.day} exercise ({a.title}) and be able to explain each design "
            f"decision out loud."
            for a in worst_per_day[:3]
        ]
        next_steps.append(
            "Practise narrating one end-to-end system you built: problem, architecture, "
            "trade-offs, failure modes, metrics."
        )
        return {
            "summary": summary,
            "strengths": strengths,
            "gaps": gaps,
            "next": next_steps,
        }
