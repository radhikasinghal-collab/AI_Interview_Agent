"""Curriculum and candidate-profile access."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.config import settings


@dataclass(frozen=True)
class Day:
    day: int
    title: str
    type: str
    tools: tuple[str, ...] = field(default_factory=tuple)
    objectives: tuple[str, ...] = field(default_factory=tuple)
    module: str | None = None


@dataclass(frozen=True)
class Curriculum:
    cohort: str
    days: dict[int, Day]

    def get(self, day: int) -> Day | None:
        return self.days.get(day)

    def day_or_placeholder(self, day: int, title: str | None = None) -> Day:
        known = self.days.get(day)
        if known is not None:
            return known
        return Day(day=day, title=title or f"Day {day}", type="UNKNOWN")


def _module_for_day(modules: list[dict], day: int) -> str | None:
    for module in modules:
        span = module.get("days") or []
        if len(span) == 2 and span[0] <= day <= span[1]:
            return module.get("title")
        if day in span:
            return module.get("title")
    return None


def load_curriculum(path: Path | None = None) -> Curriculum:
    raw = json.loads((path or settings.curriculum_path).read_text())
    modules = raw.get("modules", [])
    days: dict[int, Day] = {}
    for entry in raw.get("days", []):
        number = int(entry["day"])
        days[number] = Day(
            day=number,
            title=entry.get("title", f"Day {number}"),
            type=entry.get("type", "UNKNOWN"),
            tools=tuple(entry.get("tools", [])),
            objectives=tuple(entry.get("objectives", [])),
            module=_module_for_day(modules, number),
        )
    return Curriculum(cohort=raw.get("cohort", "AI Cohort"), days=days)


def load_candidates(path: Path | None = None) -> list[dict]:
    raw = json.loads((path or settings.candidates_path).read_text())
    return list(raw.get("candidates", []))


@lru_cache(maxsize=1)
def get_curriculum() -> Curriculum:
    return load_curriculum()


@lru_cache(maxsize=1)
def get_candidates() -> tuple[dict, ...]:
    return tuple(load_candidates())


def find_candidate(candidate_id: str) -> dict | None:
    for candidate in get_candidates():
        if candidate.get("member", {}).get("id") == candidate_id:
            return candidate
    return None
