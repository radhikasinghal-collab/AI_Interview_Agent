"""Turns a candidate profile into an ordered interview plan."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.config import settings
from app.curriculum import Curriculum, Day

STRENGTH = "strength"
STRUGGLE = "struggle"
SKIPPED = "skipped"
FAILED = "failed"

_DEPTH_ANGLES = (
    "core understanding of the concept and how the candidate applied it",
    "design trade-offs and why alternatives were rejected",
    "failure modes, debugging and what they would change in production",
)


@dataclass
class TopicSlot:
    day: int
    title: str
    focus: str
    rationale: str
    depth: int = 0
    objectives: tuple[str, ...] = field(default_factory=tuple)
    tools: tuple[str, ...] = field(default_factory=tuple)
    module: str | None = None

    @property
    def angle(self) -> str:
        return _DEPTH_ANGLES[min(self.depth, len(_DEPTH_ANGLES) - 1)]


@dataclass
class MissionFact:
    day: int
    title: str
    focus: str
    attempts: int | None
    note: str


def _mission_focus(mission: dict) -> tuple[str, str]:
    attempts = mission.get("attempts")
    if mission.get("skipped"):
        return SKIPPED, "skipped this mission entirely"
    if mission.get("passed") is False:
        return FAILED, f"did not pass after {attempts or 'several'} attempt(s)"
    if attempts is not None and attempts >= 3:
        return STRUGGLE, f"passed but needed {attempts} attempts"
    return STRENGTH, f"passed in {attempts or 1} attempt(s)"


def mission_facts(candidate: dict, curriculum: Curriculum) -> list[MissionFact]:
    facts: list[MissionFact] = []
    for mission in candidate.get("missions", []):
        day_number = int(mission["day"])
        day = curriculum.day_or_placeholder(day_number, mission.get("title"))
        focus, note = _mission_focus(mission)
        facts.append(
            MissionFact(
                day=day_number,
                title=mission.get("title") or day.title,
                focus=focus,
                attempts=mission.get("attempts"),
                note=note,
            )
        )
    return sorted(facts, key=lambda fact: fact.day)


def _slot(day: Day, fact: MissionFact, depth: int = 0) -> TopicSlot:
    rationale = {
        STRENGTH: "reported as a confident area — probe for real depth behind the pass",
        STRUGGLE: "needed multiple attempts — check whether the concept finally landed",
        FAILED: "not passed — assess the remaining misunderstanding without piling on",
        SKIPPED: "skipped — check whether the candidate can still reason about it",
    }[fact.focus]
    return TopicSlot(
        day=day.day,
        title=fact.title or day.title,
        focus=fact.focus,
        rationale=rationale,
        depth=depth,
        objectives=day.objectives,
        tools=day.tools,
        module=day.module,
    )


def build_plan(candidate: dict, curriculum: Curriculum) -> list[TopicSlot]:
    """Interleave confident and shaky topics, opening on a strength.

    Guarantees at least ``settings.min_questions`` planned questions spread over
    at least ``settings.min_days_covered`` curriculum days whenever the profile
    contains that many missions; otherwise topics are revisited at a deeper angle.
    """
    facts = mission_facts(candidate, curriculum)
    if not facts:
        return []

    strengths = [fact for fact in facts if fact.focus == STRENGTH]
    growth = [fact for fact in facts if fact.focus != STRENGTH]

    opener = None
    capstones = [fact for fact in strengths if fact.day >= 29]
    if capstones:
        opener = capstones[-1]
    elif strengths:
        opener = strengths[-1]
    else:
        opener = facts[-1]
    for bucket in (strengths, growth):
        if opener in bucket:
            bucket.remove(opener)

    ordered: list[MissionFact] = [opener]
    while strengths or growth:
        if growth:
            ordered.append(growth.pop(0))
        if strengths:
            ordered.append(strengths.pop(0))

    slots = [_slot(curriculum.day_or_placeholder(f.day, f.title), f) for f in ordered]
    slots = slots[: settings.max_questions]

    # Not enough distinct missions: revisit topics at a deeper angle.
    depth = 1
    index = 0
    while len(slots) < settings.min_questions:
        base = slots[index % max(len(ordered), 1)]
        slots.append(
            TopicSlot(
                day=base.day,
                title=base.title,
                focus=base.focus,
                rationale=base.rationale,
                depth=depth,
                objectives=base.objectives,
                tools=base.tools,
                module=base.module,
            )
        )
        index += 1
        if index % max(len(ordered), 1) == 0:
            depth += 1

    return slots[: max(settings.min_questions, min(len(slots), settings.max_questions))]


def profile_brief(candidate: dict, curriculum: Curriculum) -> str:
    """Compact, LLM-friendly rendering of the candidate's learning journey."""
    member = candidate.get("member", {})
    signals = candidate.get("signals", {})
    lines = [
        f"Name: {member.get('name', 'the candidate')}",
        f"Role: {member.get('jobRole', 'unknown')} "
        f"({member.get('yearsExperience', '?')} yrs experience)",
        f"Education: {member.get('education', 'unknown')}",
        f"Cohort status: {member.get('status', 'unknown')}",
        f"Signals: {signals.get('commitDays', '?')} commit days, "
        f"{signals.get('missionsCompleted', '?')} missions completed, "
        f"{signals.get('missionsFirstTry', '?')} passed first try",
        "Mission history:",
    ]
    for fact in mission_facts(candidate, curriculum):
        day = curriculum.day_or_placeholder(fact.day, fact.title)
        module = f" [{day.module}]" if day.module else ""
        lines.append(f"- Day {fact.day} {fact.title}{module}: {fact.note}")
    return "\n".join(lines)


def topic_brief(slot: TopicSlot) -> str:
    parts = [f"Day {slot.day} — {slot.title}"]
    if slot.module:
        parts.append(f"Module: {slot.module}")
    if slot.tools:
        parts.append("Tools: " + ", ".join(slot.tools))
    if slot.objectives:
        parts.append("Learning objectives:\n" + "\n".join(f"- {o}" for o in slot.objectives))
    parts.append(f"Why this topic: {slot.rationale}")
    parts.append(f"Angle for this question: {slot.angle}")
    return "\n".join(parts)
