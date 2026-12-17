"""Typed authored interface http contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts.foundation.common import DeclRef, NoteState, OperationPortRefState


@dataclass(frozen=True, slots=True, kw_only=True)
class RepresentationState:
    kind: str
    media_type: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpInputState:
    kind: Literal[
        "path",
        "query",
        "query-object",
        "header",
        "cookie",
        "precondition",
        "body",
        "multipart",
        "form",
    ]
    name: str | None = None
    representation: RepresentationState | None = None
    exposed: Literal[True] | None = None
    confirmed_by: DeclRef | None = None


@dataclass(frozen=True, slots=True)
class HttpInputBindingState:
    port: OperationPortRefState
    source: HttpInputState


@dataclass(frozen=True, slots=True)
class HttpResponseHeaderState:
    name: str
    value: str | None = None
    field: str | None = None


@dataclass(frozen=True, slots=True)
class HttpFileState:
    content: str
    file_name: str | None = None
    content_type: str | None = None


@dataclass(frozen=True, slots=True)
class HttpOutputState:
    status: int
    representations: tuple[RepresentationState, ...]
    headers: tuple[HttpResponseHeaderState, ...] = ()
    entity_tag: str | None = None
    paging: Literal["body", "link-header"] | None = None
    file: HttpFileState | None = None
    exclude: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class HttpOutputBindingState:
    port: OperationPortRefState
    response: HttpOutputState
    member: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpFailureState:
    failure: DeclRef
    status: int
    representation: RepresentationState | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpCredentialState:
    kind: Literal["cookie", "bearer"]
    name: str | None = None
    max_age: int | None = None
    same_site: Literal["lax", "strict", "none"] | None = None


@dataclass(frozen=True, slots=True)
class HttpCredentialIssueState:
    cookie: HttpCredentialState
    field: str


@dataclass(frozen=True, slots=True, kw_only=True)
class QueryStyleState:
    arrays: Literal["repeat", "comma", "brackets"] | None = None
    objects: Literal["flat", "deep"] | None = None
    dates: Literal["iso", "epoch"] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpFacetState:
    method: str
    path: str
    description: str | None = None
    tags: tuple[str, ...] | None = None
    roles: tuple[str, ...] | None = None
    notes: tuple[NoteState, ...] | None = None
    inputs: tuple[HttpInputBindingState, ...] = ()
    outputs: tuple[HttpOutputBindingState, ...] = ()
    failures: tuple[HttpFailureState, ...] = ()
    auth: tuple[HttpCredentialState, ...] | None = None
    issue: tuple[HttpCredentialIssueState, ...] | None = None
    clear: tuple[HttpCredentialState, ...] | None = None
    origin: Literal["any"] | None = None
    query_style: QueryStyleState | None = None
