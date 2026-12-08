"""Typed session lifecycle contracts for template servers."""

from __future__ import annotations

from dataclasses import dataclass


def _require_text(value: str, field: str) -> None:
    if not value.strip():
        raise ValueError(f"{field} must not be empty")


@dataclass(frozen=True, slots=True)
class SessionOpenRequest:
    client_id: str

    def __post_init__(self) -> None:
        _require_text(self.client_id, "client_id")


@dataclass(frozen=True, slots=True)
class SessionOpenResponse:
    session_id: str

    def __post_init__(self) -> None:
        _require_text(self.session_id, "session_id")


@dataclass(frozen=True, slots=True)
class SessionAttach:
    client_id: str
    session_id: str

    def __post_init__(self) -> None:
        _require_text(self.client_id, "client_id")
        _require_text(self.session_id, "session_id")


@dataclass(frozen=True, slots=True)
class SessionAttached:
    session_id: str

    def __post_init__(self) -> None:
        _require_text(self.session_id, "session_id")


@dataclass(frozen=True, slots=True)
class SessionClose:
    client_id: str
    session_id: str

    def __post_init__(self) -> None:
        _require_text(self.client_id, "client_id")
        _require_text(self.session_id, "session_id")


@dataclass(frozen=True, slots=True)
class SessionClosed:
    session_id: str

    def __post_init__(self) -> None:
        _require_text(self.session_id, "session_id")
