"""In-memory interview session store with TTL eviction."""

from __future__ import annotations

import threading
import time

from app.config import Settings, settings
from app.interview import InterviewSession


class SessionStore:
    def __init__(self, config: Settings | None = None) -> None:
        self._config = config or settings
        self._lock = threading.Lock()
        self._sessions: dict[str, InterviewSession] = {}

    def get(self, session_id: str) -> InterviewSession | None:
        with self._lock:
            self._evict_expired()
            return self._sessions.get(session_id)

    def put(self, session: InterviewSession) -> None:
        with self._lock:
            self._evict_expired()
            self._sessions[session.session_id] = session

    def drop(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def __len__(self) -> int:
        with self._lock:
            return len(self._sessions)

    def _evict_expired(self) -> None:
        cutoff = time.time() - self._config.session_ttl_seconds
        stale = [key for key, value in self._sessions.items() if value.updated_at < cutoff]
        for key in stale:
            del self._sessions[key]
