from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias

from dryv_compiler.mapping.encode import JsonValue


class CanonicalRecordKind(StrEnum):
    INFO = "info"
    GROUP = "group"
    PRIMITIVE_PROPERTY = "property-primitive"
    ENUM_PROPERTY = "property-enum"
    COMPOSITE_PROPERTY = "property-composite"
    LITERAL_PROPERTY = "property-literal"
    UNION_PROPERTY = "property-union"
    RECORD_PROPERTY = "property-record"
    TUPLE_PROPERTY = "property-tuple"
    GENERIC_PROPERTY = "property-generic"
    TEMPORAL_PROPERTY = "property-temporal"
    SCHEMA = "schema"
    QUERY = "query"
    EXPRESSION = "expression"
    POLICY = "policy"
    FAILURE = "failure"
    EVENT = "event"
    OPERATION = "operation"
    VIEW = "view"
    WORKFLOW = "workflow"
    SURFACE = "surface"
    THEME = "theme"
    FEATURE = "feature"
    APPLICATION = "application"
    STORE = "store"


class DiagnosticSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


CanonicalPayload: TypeAlias = dict[str, JsonValue]
"""One canonical record value: the JSON the hosted engine validates on ingestion."""


@dataclass(frozen=True, slots=True)
class ProtocolSourceLocation:
    path: str
    line: int | None = None
    column: int | None = None

    def __post_init__(self) -> None:
        if not self.path.strip():
            raise ValueError("source path must not be empty")
        if self.line is not None and self.line < 1:
            raise ValueError("source line must be >= 1")
        if self.column is not None and self.column < 1:
            raise ValueError("source column must be >= 1")


@dataclass(frozen=True, slots=True)
class CompileRequest:
    session_id: str
    entrypoint: str
    protocol_versions: tuple[str, ...]
    runtime_ir_versions: tuple[str, ...]
    batch_size: int = 64

    def __post_init__(self) -> None:
        if not self.session_id.strip():
            raise ValueError("session_id must not be empty")
        if not self.entrypoint.strip():
            raise ValueError("entrypoint must not be empty")
        if not self.protocol_versions:
            raise ValueError("protocol_versions must not be empty")
        if not self.runtime_ir_versions:
            raise ValueError("runtime_ir_versions must not be empty")
        if self.batch_size < 1 or self.batch_size > 4096:
            raise ValueError("batch_size must be between 1 and 4096")


@dataclass(frozen=True, slots=True)
class CancelRequest:
    session_id: str

    def __post_init__(self) -> None:
        if not self.session_id.strip():
            raise ValueError("session_id must not be empty")


@dataclass(frozen=True, slots=True)
class ProviderHello:
    compiler_id: str
    compiler_version: str
    author_version: str
    author_compatibility: str
    author_representation: str
    protocol_versions: tuple[str, ...]
    runtime_ir_versions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class BeginMessage:
    session_id: str
    protocol_version: str
    runtime_ir_version: str
    document_key: str
    author_version: str
    compiler_version: str
    author_representation: str
    source: ProtocolSourceLocation


@dataclass(frozen=True, slots=True)
class CanonicalRecord:
    kind: CanonicalRecordKind
    name: str | None
    value: CanonicalPayload
    source: ProtocolSourceLocation | None = None

    def __post_init__(self) -> None:
        if self.kind is CanonicalRecordKind.INFO:
            if self.name is not None:
                raise ValueError("info record must not have a name")
        elif self.name is None or not self.name.strip():
            raise ValueError("named canonical records require a non-empty name")


@dataclass(frozen=True, slots=True)
class BatchMessage:
    session_id: str
    seq: int
    records: tuple[CanonicalRecord, ...]

    def __post_init__(self) -> None:
        if self.seq < 1:
            raise ValueError("batch sequence must be >= 1")
        if not self.records:
            raise ValueError("batch records must not be empty")


@dataclass(frozen=True, slots=True)
class DiagnosticMessage:
    session_id: str
    severity: DiagnosticSeverity
    code: str
    message: str
    source: ProtocolSourceLocation | None = None


@dataclass(frozen=True, slots=True)
class EndMessage:
    session_id: str
    seq: int
    item_count: int
    digest: str


@dataclass(frozen=True, slots=True)
class ErrorMessage:
    session_id: str
    code: str
    message: str
    source: ProtocolSourceLocation | None = None


@dataclass(frozen=True, slots=True)
class CancelledMessage:
    session_id: str
    message: str = "authoring compilation cancelled"


AuthoringServerMessage: TypeAlias = (
    ProviderHello
    | BeginMessage
    | BatchMessage
    | DiagnosticMessage
    | EndMessage
    | ErrorMessage
    | CancelledMessage
)
