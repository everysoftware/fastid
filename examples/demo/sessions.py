# ruff: noqa: RUF001
import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

MAX_SESSIONS = 512


@dataclass
class PendingAuthorization:
    state: str
    verifier: str
    scopes: list[str]
    created_at: float


@dataclass
class SessionEvent:
    timestamp: str
    category: str
    message: str
    tone: str = "accent"


@dataclass
class DemoSession:
    csrf: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    created_at: float = field(default_factory=time.monotonic)
    pending: PendingAuthorization | None = None
    tokens: dict[str, Any] = field(default_factory=dict)
    userinfo: dict[str, Any] = field(default_factory=dict)
    claims: dict[str, Any] = field(default_factory=dict)
    requested: list[str] = field(default_factory=list)
    events: list[SessionEvent] = field(default_factory=list)
    notice: str = ""
    error: str = ""
    expires_at: float | None = None

    def event(self, message: str, *, category: str = "Сессия", tone: str = "accent") -> None:
        stamp = datetime.now(UTC).astimezone().strftime("%H:%M:%S")
        self.events = [SessionEvent(stamp, category, message, tone), *self.events][:12]


class SessionStore:
    def __init__(self, ttl: int = 3600) -> None:
        self.ttl = ttl
        self.records: dict[str, DemoSession] = {}

    def get(self, session_id: str) -> DemoSession | None:
        session = self.records.get(session_id)
        if session and time.monotonic() - session.created_at >= self.ttl:
            self.records.pop(session_id, None)
            return None
        return session

    def create(self, session: DemoSession | None = None) -> tuple[str, DemoSession]:
        now = time.monotonic()
        self.records = {key: value for key, value in self.records.items() if now - value.created_at < self.ttl}
        if len(self.records) >= MAX_SESSIONS:
            del self.records[next(iter(self.records))]
        key = secrets.token_urlsafe(32)
        self.records[key] = session or DemoSession()
        return key, self.records[key]

    def delete(self, session_id: str) -> None:
        self.records.pop(session_id, None)
