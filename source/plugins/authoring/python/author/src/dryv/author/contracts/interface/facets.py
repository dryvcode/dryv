"""Typed authored interface facets contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts.foundation.common import DurationState, NoteState
from dryv.author.contracts.interface.http import HttpFacetState


@dataclass(frozen=True, slots=True, kw_only=True)
class WebSocketFacetState:
    path: str
    description: str | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RpcFacetState:
    method: str | None = None
    description: str | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DailyScheduleState:
    hour: int
    minute: int = 0
    time_zone: str = "UTC"
    kind: Literal["daily"] = "daily"


@dataclass(frozen=True, slots=True)
class IntervalScheduleState:
    every: DurationState
    kind: Literal["interval"] = "interval"


@dataclass(frozen=True, slots=True, kw_only=True)
class ScheduleFacetState:
    schedule: DailyScheduleState | IntervalScheduleState
    description: str | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationFacetsState:
    """Operation reachability, at most one facet per kind (decision 0012)."""

    http: HttpFacetState | None = None
    websocket: WebSocketFacetState | None = None
    rpc: RpcFacetState | None = None
    schedule: ScheduleFacetState | None = None
