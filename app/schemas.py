"""Request/response contracts for POST /api/interview."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Mission(BaseModel):
    model_config = ConfigDict(extra="allow")

    day: int
    title: str | None = None
    passed: bool | None = None
    attempts: int | None = None
    skipped: bool | None = None


class Signals(BaseModel):
    model_config = ConfigDict(extra="allow")

    commitDays: int | None = None
    missionsCompleted: int | None = None
    missionsFirstTry: int | None = None


class Member(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    name: str | None = None
    jobRole: str | None = None
    yearsExperience: int | None = None
    education: str | None = None
    status: str | None = None


class Candidate(BaseModel):
    model_config = ConfigDict(extra="allow")

    member: Member = Field(default_factory=Member)
    missions: list[Mission] = Field(default_factory=list)
    signals: Signals = Field(default_factory=Signals)


class InterviewRequest(BaseModel):
    sessionId: str = Field(min_length=1)
    candidate: Candidate | None = None
    message: str | None = None


class Feedback(BaseModel):
    summary: str
    strengths: list[str]
    gaps: list[str]
    next: list[str]


class TopicCoverage(BaseModel):
    day: int
    title: str
    questionsAsked: int
    score: float | None = None


class InterviewProgress(BaseModel):
    questionsAsked: int
    questionsPlanned: int
    daysCovered: list[int]
    currentDay: int | None = None
    currentTopic: str | None = None


class InterviewResponse(BaseModel):
    reply: str
    done: bool
    progress: InterviewProgress | None = None
    coverage: list[TopicCoverage] | None = None
    feedback: Feedback | None = None
