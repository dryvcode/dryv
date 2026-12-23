"""Typed authored foundation common contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias

CanonicalScalar: TypeAlias = bool | int | float | str

CanonicalValue: TypeAlias = (
    CanonicalScalar | list["CanonicalValue"] | dict[str, "CanonicalValue"] | None
)

REF_KEY = {"key": "$ref"}

DeclarationKind: TypeAlias = Literal[
    "group",
    "primitive",
    "enum",
    "composite",
    "literal",
    "union",
    "record",
    "tuple",
    "generic",
    "temporal",
    "schema",
    "query",
    "expression",
    "policy",
    "failure",
    "event",
    "operation",
    "view",
    "workflow",
    "surface",
    "theme",
    "feature",
    "application",
]

PropertyKind: TypeAlias = Literal[
    "primitive",
    "enum",
    "composite",
    "literal",
    "union",
    "record",
    "tuple",
    "generic",
    "temporal",
]

PROPERTY_KINDS: frozenset[str] = frozenset(
    {"primitive", "enum", "composite", "literal", "union", "record", "tuple", "generic", "temporal"}
)

PortDirection: TypeAlias = Literal["input", "output"]

SchemaRole: TypeAlias = Literal[
    "entity",
    "value",
    "request",
    "response",
    "command",
    "find",
    "filter",
    "event",
    "view-model",
    "config",
]

ViewRole: TypeAlias = Literal["list", "detail", "form", "dashboard", "wizard", "search"]

PolicyRole: TypeAlias = Literal[
    "authentication", "authorization", "ownership", "rate", "feature-flag"
]

EventRole: TypeAlias = Literal["domain", "integration", "notification"]

WorkflowRole: TypeAlias = Literal["saga", "process", "approval", "scheduled"]

NoteLabel: TypeAlias = Literal[
    "summary",
    "explanation",
    "note",
    "warning",
    "important",
    "advice",
    "comment",
    "example",
    "security",
    "usage",
    "implementation",
]

StringFormat: TypeAlias = Literal[
    "uuid",
    "ulid",
    "email",
    "url",
    "uri",
    "hostname",
    "ip",
    "ipv4",
    "ipv6",
    "phone",
    "e164",
    "slug",
    "hex-color",
    "base64",
    "hex",
    "jwt",
    "semver",
    "mime-type",
    "locale",
    "language-tag",
    "country-code",
    "currency-code",
    "path",
    "file-path",
    "file-name",
    "regex",
    "html",
    "markdown",
    "json",
    "yaml",
    "xml",
    "csv",
]


class DeclarationIdentity:
    """Opaque author-side identity. Canonical IR never contains it."""

    __slots__ = ("label",)

    def __init__(self, label: str) -> None:
        self.label = label

    def __repr__(self) -> str:
        return f"DeclarationIdentity({self.label!r})"


@dataclass(frozen=True, slots=True)
class DeclRef:
    kind: DeclarationKind
    identity: DeclarationIdentity = field(compare=False)
    # Identity comparison is explicit so equal-looking refs to different declarations differ.

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, DeclRef)
            and other.kind == self.kind
            and other.identity is self.identity
        )

    def __hash__(self) -> int:
        return hash((self.kind, id(self.identity)))


@dataclass(frozen=True, slots=True)
class SchemaFieldRefState:
    schema: DeclRef
    field: str


@dataclass(frozen=True, slots=True)
class OperationPortRefState:
    operation: DeclRef
    direction: PortDirection
    index: int
    field: str | None = None
    path: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class WorkflowPortRefState:
    workflow: DeclRef
    direction: PortDirection
    index: int


@dataclass(frozen=True, slots=True)
class WorkflowStepRefState:
    workflow: DeclRef
    step: str


@dataclass(frozen=True, slots=True)
class ViewContextRefState:
    view: DeclRef
    context: str


@dataclass(frozen=True, slots=True)
class SourceLocation:
    path: str
    line: int | None = None
    column: int | None = None


@dataclass(frozen=True, slots=True)
class NoteState:
    kind: NoteLabel
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LengthState:
    exact: int | None = None
    min: int | None = None
    max: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RangeState:
    min: int | float | None = None
    max: int | float | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PatternState:
    match: tuple[str, ...] | None = None
    starts: tuple[str, ...] | None = None
    ends: tuple[str, ...] | None = None
    allow: tuple[str, ...] | None = None
    deny: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TemporalDurationState:
    years: int | None = None
    months: int | None = None
    days: int | None = None
    hours: int | None = None
    minutes: int | None = None
    seconds: int | float | None = None
    milliseconds: int | None = None


@dataclass(frozen=True, slots=True)
class DurationState:
    seconds: int


@dataclass(frozen=True, slots=True, kw_only=True)
class DeprecationState:
    since: str
    reason: str
    replaced_by: DeclRef | None = None
