"""Runtime configuration for the interview agent."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    curriculum_path: Path
    candidates_path: Path
    frontend_dir: Path

    openai_api_key: str | None
    openai_base_url: str
    openai_model: str
    request_timeout: float
    temperature: float

    min_questions: int
    max_questions: int
    min_days_covered: int
    max_followups_per_topic: int
    session_ttl_seconds: int

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openai_api_key)


def load_settings() -> Settings:
    return Settings(
        curriculum_path=Path(os.getenv("CURRICULUM_PATH", REPO_ROOT / "curriculum.json")),
        candidates_path=Path(os.getenv("CANDIDATES_PATH", REPO_ROOT / "candidates.json")),
        frontend_dir=Path(os.getenv("FRONTEND_DIR", REPO_ROOT / "frontend")),
        openai_api_key=(os.getenv("OPENAI_API_KEY") or "").strip() or None,
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        request_timeout=_float_env("LLM_TIMEOUT_SECONDS", 45.0),
        temperature=_float_env("LLM_TEMPERATURE", 0.4),
        min_questions=_int_env("MIN_QUESTIONS", 8),
        max_questions=_int_env("MAX_QUESTIONS", 12),
        min_days_covered=_int_env("MIN_DAYS_COVERED", 4),
        max_followups_per_topic=_int_env("MAX_FOLLOWUPS_PER_TOPIC", 2),
        session_ttl_seconds=_int_env("SESSION_TTL_SECONDS", 3 * 60 * 60),
    )


settings = load_settings()
