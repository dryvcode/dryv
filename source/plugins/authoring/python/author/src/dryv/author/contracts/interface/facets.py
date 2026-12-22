"""Typed authored interface facets contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts.foundation.common import (
    DurationState,
    NoteState,
    OperationPortRefState,
)
from dryv.author.contracts.interface.http import HttpFacetState


@dataclass(frozen=True, slots=True)
class WebSocketPathInputState:
    name: str
    kind: Literal["path"] = "path"


@dataclass(frozen=True, slots=True)
class WebSocketOpeningInputState:
    kind: Literal["opening"] = "opening"


@dataclass(frozen=True, slots=True)
class WebSocketInputBindingState:
    port: OperationPortRefState
    source: WebSocketPathInputState | WebSocketOpeningInputState


@dataclass(frozen=True, slots=True, kw_only=True)
class WebSocketFacetState:
    path: str
    inputs: tuple[WebSocketInputBindingState, ...] = ()
    recheck: DurationState | None = None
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
    skipped: Literal["after", "skip"] | None = None
    repeated: Literal["first", "second", "both"] | None = None
    kind: Literal["daily"] = "daily"


@dataclass(frozen=True, slots=True)
class IntervalScheduleState:
    every: DurationState
    kind: Literal["interval"] = "interval"


@dataclass(frozen=True, slots=True, kw_only=True)
class ScheduleFacetState:
    schedule: DailyScheduleState | IntervalScheduleState
    authority: Literal["system"] | None = None
    overlap: Literal["skip", "queue", "allow"] | None = None
    missed: Literal["skip", "catch-up", "merge"] | None = None
    batch: int | None = None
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
