"""In-memory store for explicit template-server sessions."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4

from .session import TemplateServerSession


class SessionNotFoundError(LookupError):
    pass


@dataclass(slots=True)
class SessionStore:
    _sessions: list[TemplateServerSession] = field(default_factory=list)

    def create(self, client_id: str) -> TemplateServerSession:
        session = TemplateServerSession(session_id=uuid4().hex, client_id=client_id)
        self._sessions.append(session)
        return session

    def require(self, session_id: str) -> TemplateServerSession:
        for session in self._sessions:
            if session.session_id == session_id:
                return session
        raise SessionNotFoundError(session_id)

    def remove(self, session_id: str) -> TemplateServerSession:
        for index, session in enumerate(self._sessions):
            if session.session_id == session_id:
                removed = self._sessions.pop(index)
                removed.clear()
                return removed
        raise SessionNotFoundError(session_id)
