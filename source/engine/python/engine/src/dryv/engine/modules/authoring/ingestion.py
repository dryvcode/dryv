from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Final, TypeVar

from pydantic import BaseModel, TypeAdapter, ValidationError

from dryv.engine.contracts.authoring import AUTHORING_PROTOCOL_VERSION
from dryv.engine.contracts.semantic import (
    Application,
    BooleanProperty,
    CliSurface,
    CompositeProperty,
    DesktopSurface,
    DryvIR,
    EmbeddedSurface,
    EnumProperty,
    Event,
    Expression,
    Failure,
    Feature,
    FileProperty,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    GenericProperty,
    Group,
    Info,
    JsonProperty,
    LiteralProperty,
    MobileSurface,
    NumberProperty,
    Operation,
    Policy,
    PrimitiveProperty,
    Properties,
    RecordProperty,
    Schema,
    StringProperty,
    Surface,
    TemporalProperty,
    Theme,
    TupleProperty,
    UnionProperty,
    View,
    WebSurface,
    Workflow,
)
from dryv.engine.contracts.semantic.composition.stores import Store
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from .ingestion_error import AuthoringIngestionError
from .provenance import AuthoringSourceLocation, located, record_ref, source_location

_RUNTIME_IR_VERSION: Final = "dryv.ir/v1alpha1"
_QUERY_ADAPTER: Final[TypeAdapter[Query | TransactionQuery]] = TypeAdapter(Query | TransactionQuery)
_SURFACE_ADAPTER: Final[TypeAdapter[Surface]] = TypeAdapter(Surface)
_EXPRESSION_ADAPTER: Final[TypeAdapter[Expression]] = TypeAdapter(Expression)
_GENERIC_PROPERTY_ADAPTER: Final[TypeAdapter[GenericProperty]] = TypeAdapter(GenericProperty)
_PRIMITIVE_PROPERTY_ADAPTER: Final[TypeAdapter[PrimitiveProperty]] = TypeAdapter(PrimitiveProperty)
_SURFACE_TYPES = (WebSurface, MobileSurface, DesktopSurface, CliSurface, EmbeddedSurface)
_GENERIC_PROPERTY_TYPES = (GenericDefinitionProperty, GenericApplicationProperty)
_PRIMITIVE_PROPERTY_TYPES = (
    StringProperty,
    NumberProperty,
    BooleanProperty,
    FileProperty,
    JsonProperty,
)


@dataclass(frozen=True, slots=True)
class AuthoringIngestionCompletion:
    completed: bool
    item_count: int
    digest: str
    document: DryvIR
    source_provenance: dict[str, AuthoringSourceLocation] = field(default_factory=dict)


_RECORD_MODELS: dict[str, type[BaseModel]] = {
    "info": Info,
    "store": Store,
    "group": Group,
    "property-enum": EnumProperty,
    "property-composite": CompositeProperty,
    "property-literal": LiteralProperty,
    "property-union": UnionProperty,
    "property-record": RecordProperty,
    "property-tuple": TupleProperty,
    "property-temporal": TemporalProperty,
    "schema": Schema,
    "query": Query,
    "policy": Policy,
    "failure": Failure,
    "event": Event,
    "operation": Operation,
    "view": View,
    "workflow": Workflow,
    "theme": Theme,
    "feature": Feature,
    "application": Application,
}

ModelT = TypeVar("ModelT", bound=BaseModel)


@dataclass(slots=True)
class _Session:
    session_id: str
    build_id: str
    begun: bool = False
    ended: bool = False
    hello_seen: bool = False
    document_key: str | None = None
    runtime_ir_version: str | None = None
    expected_next_seq: int = 1
    item_count: int = 0
    digest: Any = None
    info: Info | None = None
    registries: dict[str, dict[str, BaseModel]] = field(default_factory=dict)
    source_provenance: dict[str, AuthoringSourceLocation] = field(default_factory=dict)
    completion_digest: str | None = None

    def _require_session(self, payload: dict[str, Any]) -> None:
        value = payload.get("session_id")
        if value != self.session_id:
            raise AuthoringIngestionError(
                f"authoring frame session_id mismatch: expected {self.session_id!r}, received {value!r}"
            )

    def ingest(self, frame: str) -> None:
        if self.ended:
            raise AuthoringIngestionError("authoring stream received data after end")
        try:
            payload = json.loads(frame)
        except json.JSONDecodeError as exc:
            raise AuthoringIngestionError("authoring frame is not valid JSON") from exc
        if not isinstance(payload, dict):
            raise AuthoringIngestionError("authoring frame must be a JSON object")

        message_type = payload.get("type")
        if message_type == "provider-hello":
            self._ingest_hello(payload)
            return
        if message_type == "begin":
            self._ingest_begin(payload)
            return
        if message_type == "batch":
            self._ingest_batch(payload)
            return
        if message_type == "diagnostic":
            self._require_session(payload)
            return
        if message_type == "end":
            self._ingest_end(payload)
            return
        if message_type == "error":
            self._require_session(payload)
            raise AuthoringIngestionError(
                str(payload.get("message") or "authoring compiler failed")
            )
        if message_type == "cancelled":
            self._require_session(payload)
            raise AuthoringIngestionError(
                str(payload.get("message") or "authoring compilation cancelled")
            )
        raise AuthoringIngestionError(f"unsupported authoring message type {message_type!r}")

    def _ingest_hello(self, payload: dict[str, Any]) -> None:
        if self.hello_seen or self.begun:
            raise AuthoringIngestionError("provider-hello must be the first protocol frame")
        protocol_versions = payload.get("protocol_versions")
        runtime_versions = payload.get("runtime_ir_versions")
        if (
            not isinstance(protocol_versions, list)
            or AUTHORING_PROTOCOL_VERSION not in protocol_versions
        ):
            raise AuthoringIngestionError(
                "authoring provider does not advertise the negotiated Dryv Authoring Protocol"
            )
        if not isinstance(runtime_versions, list) or _RUNTIME_IR_VERSION not in runtime_versions:
            raise AuthoringIngestionError(
                "authoring provider does not advertise the supported Runtime IR version"
            )
        self.hello_seen = True

    def _ingest_begin(self, payload: dict[str, Any]) -> None:
        self._require_session(payload)
        if not self.hello_seen:
            raise AuthoringIngestionError("authoring begin arrived before provider-hello")
        if self.begun:
            raise AuthoringIngestionError("authoring stream contains duplicate begin")

        protocol_version = payload.get("protocol_version")
        runtime_ir_version = payload.get("runtime_ir_version")
        document_key = payload.get("document_key")
        if protocol_version != AUTHORING_PROTOCOL_VERSION:
            raise AuthoringIngestionError(
                f"unsupported authoring protocol version {protocol_version!r}"
            )
        if runtime_ir_version != _RUNTIME_IR_VERSION:
            raise AuthoringIngestionError(f"unsupported Runtime IR version {runtime_ir_version!r}")
        if not isinstance(document_key, str) or not document_key.strip():
            raise AuthoringIngestionError("authoring begin requires document_key")

        self.runtime_ir_version = runtime_ir_version
        self.document_key = document_key
        self.digest = hashlib.sha256()
        self.digest.update(runtime_ir_version.encode("utf-8"))
        self.digest.update(b"\n")
        self.digest.update(document_key.encode("utf-8"))
        self.digest.update(b"\n")
        self.begun = True

    def _record_model(self, kind: str, value: Any) -> BaseModel:
        try:
            if kind == "query":
                return _QUERY_ADAPTER.validate_python(value)
            if kind == "surface":
                return _SURFACE_ADAPTER.validate_python(value)
            if kind == "expression":
                return _EXPRESSION_ADAPTER.validate_python(value)
            if kind == "property-generic":
                return _GENERIC_PROPERTY_ADAPTER.validate_python(value)
            if kind == "property-primitive":
                return _PRIMITIVE_PROPERTY_ADAPTER.validate_python(value)
            model_type = _RECORD_MODELS.get(kind)
            if model_type is None:
                raise AuthoringIngestionError(f"unsupported canonical record kind {kind!r}")
            return model_type.model_validate(value)
        except ValidationError as exc:
            raise AuthoringIngestionError(f"invalid canonical {kind} record: {exc}") from exc

    def _ingest_record(self, item: Any) -> None:
        if not isinstance(item, dict):
            raise AuthoringIngestionError("authoring batch items must be objects")
        kind = item.get("kind")
        name = item.get("name")
        value = item.get("value")
        source = source_location(item.get("source"))
        if not isinstance(kind, str):
            raise AuthoringIngestionError("authoring record kind must be a string")
        try:
            model = self._record_model(kind, value)
        except AuthoringIngestionError as exc:
            if source is None:
                raise
            ref = record_ref(kind, name)
            raise AuthoringIngestionError(f"{located(ref, {ref: source})} {exc}") from exc

        if kind == "info":
            if name is not None:
                raise AuthoringIngestionError("info record must not have a name")
            if self.info is not None:
                raise AuthoringIngestionError("authoring stream contains duplicate info record")
            if not isinstance(model, Info):
                raise AuthoringIngestionError("info record resolved to unexpected model")
            self.info = model
        else:
            if not isinstance(name, str) or not name.strip():
                raise AuthoringIngestionError(f"canonical {kind} record requires a non-empty name")
            registry = self.registries.setdefault(kind, {})
            if name in registry:
                raise AuthoringIngestionError(f"duplicate canonical {kind} record {name!r}")
            registry[name] = model

        if source is not None:
            self.source_provenance[record_ref(kind, name)] = source

        semantic: dict[str, Any] = {"kind": kind, "value": value}
        if name is not None:
            semantic["name"] = name
        if self.digest is None:
            raise AuthoringIngestionError("authoring digest was not initialized")
        self.digest.update(
            json.dumps(
                semantic,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        )
        self.digest.update(b"\n")
        self.item_count += 1

    def _ingest_batch(self, payload: dict[str, Any]) -> None:
        self._require_session(payload)
        if not self.begun:
            raise AuthoringIngestionError("authoring batch arrived before begin")
        seq = payload.get("seq")
        if seq != self.expected_next_seq:
            raise AuthoringIngestionError(
                f"authoring batch sequence mismatch: expected {self.expected_next_seq}, received {seq!r}"
            )
        items = payload.get("items")
        if not isinstance(items, list) or not items:
            raise AuthoringIngestionError("authoring batch items must be a non-empty array")
        for item in items:
            self._ingest_record(item)
        self.expected_next_seq += 1

    def _ingest_end(self, payload: dict[str, Any]) -> None:
        self._require_session(payload)
        if not self.begun:
            raise AuthoringIngestionError("authoring end arrived before begin")
        seq = payload.get("seq")
        if seq != self.expected_next_seq:
            raise AuthoringIngestionError(
                f"authoring end sequence mismatch: expected {self.expected_next_seq}, received {seq!r}"
            )
        item_count = payload.get("item_count")
        if item_count != self.item_count:
            raise AuthoringIngestionError(
                f"authoring item count mismatch: expected {self.item_count}, received {item_count!r}"
            )
        if self.digest is None:
            raise AuthoringIngestionError("authoring digest is unavailable")
        digest = payload.get("digest")
        expected = f"sha256:{self.digest.hexdigest()}"
        if digest != expected:
            raise AuthoringIngestionError(
                f"authoring digest mismatch: expected {expected!r}, received {digest!r}"
            )
        self.completion_digest = expected
        self.ended = True

    def _registry(self, kind: str, expected: type[ModelT]) -> dict[str, ModelT]:
        result: dict[str, ModelT] = {}
        for name, value in self.registries.get(kind, {}).items():
            if not isinstance(value, expected):
                raise AuthoringIngestionError(
                    f"canonical registry {kind!r} contains unexpected {type(value).__name__}"
                )
            result[name] = value
        return result

    def _queries(self) -> dict[str, Query | TransactionQuery]:
        result: dict[str, Query | TransactionQuery] = {}
        for name, value in self.registries.get("query", {}).items():
            if not isinstance(value, (Query, TransactionQuery)):
                raise AuthoringIngestionError("query registry contains an invalid typed definition")
            result[name] = value
        return result

    def _primitives(self) -> dict[str, PrimitiveProperty]:
        result: dict[str, PrimitiveProperty] = {}
        for name, value in self.registries.get("property-primitive", {}).items():
            if not isinstance(value, _PRIMITIVE_PROPERTY_TYPES):
                raise AuthoringIngestionError(
                    "canonical registry 'property-primitive' contains unexpected "
                    f"{type(value).__name__}"
                )
            result[name] = value
        return result

    def _generics(self) -> dict[str, GenericProperty]:
        result: dict[str, GenericProperty] = {}
        for name, value in self.registries.get("property-generic", {}).items():
            if not isinstance(value, _GENERIC_PROPERTY_TYPES):
                raise AuthoringIngestionError(
                    "canonical registry 'property-generic' contains unexpected "
                    f"{type(value).__name__}"
                )
            result[name] = value
        return result

    def _expressions(self) -> dict[str, Expression]:
        result: dict[str, Expression] = {}
        for name, value in self.registries.get("expression", {}).items():
            if not isinstance(value, Expression):
                raise AuthoringIngestionError(
                    f"canonical registry 'expression' contains unexpected {type(value).__name__}"
                )
            result[name] = value
        return result

    def _surfaces(self) -> dict[str, Surface]:
        result: dict[str, Surface] = {}
        for name, value in self.registries.get("surface", {}).items():
            if not isinstance(value, _SURFACE_TYPES):
                raise AuthoringIngestionError(
                    f"canonical registry 'surface' contains unexpected {type(value).__name__}"
                )
            result[name] = value
        return result

    def finalize(self) -> AuthoringIngestionCompletion:
        if not self.ended or self.completion_digest is None:
            raise AuthoringIngestionError(
                "authoring stream ended without an explicit valid end message"
            )
        if self.info is None or self.document_key is None:
            raise AuthoringIngestionError(
                "authoring stream did not provide required document metadata"
            )

        document = DryvIR(
            version=_RUNTIME_IR_VERSION,
            key=self.document_key,
            info=self.info,
            groups=self._registry("group", Group),
            properties=Properties(
                primitives=self._primitives(),
                enums=self._registry("property-enum", EnumProperty),
                composites=self._registry("property-composite", CompositeProperty),
                literals=self._registry("property-literal", LiteralProperty),
                unions=self._registry("property-union", UnionProperty),
                records=self._registry("property-record", RecordProperty),
                tuples=self._registry("property-tuple", TupleProperty),
                generics=self._generics(),
                temporal=self._registry("property-temporal", TemporalProperty),
            ),
            schemas=self._registry("schema", Schema),
            queries=self._queries(),
            expressions=self._expressions(),
            policies=self._registry("policy", Policy),
            failures=self._registry("failure", Failure),
            events=self._registry("event", Event),
            operations=self._registry("operation", Operation),
            views=self._registry("view", View),
            workflows=self._registry("workflow", Workflow),
            surfaces=self._surfaces(),
            themes=self._registry("theme", Theme),
            features=self._registry("feature", Feature),
            applications=self._registry("application", Application),
            stores=self._registry("store", Store),
        )

        validation = validate_runtime_ir(document)
        if not validation.valid:
            details = "; ".join(
                f"{located(diagnostic.path, self.source_provenance)} "
                f"[{diagnostic.code}] {diagnostic.message}"
                for diagnostic in validation.diagnostics
                if diagnostic.severity == "error"
            )
            raise AuthoringIngestionError(f"canonical Runtime IR validation failed: {details}")

        return AuthoringIngestionCompletion(
            completed=True,
            item_count=self.item_count,
            digest=self.completion_digest,
            document=document,
            source_provenance=dict(sorted(self.source_provenance.items())),
        )


class AuthoringIngestionManager:
    """Bounded in-process Runtime owner for active and completed authoring builds."""

    def __init__(self, *, max_sessions: int = 64) -> None:
        if max_sessions < 1:
            raise ValueError("max_sessions must be positive")
        self._max_sessions = max_sessions
        self._sessions: dict[tuple[str, str], _Session] = {}
        self._completed: dict[tuple[str, str], AuthoringIngestionCompletion] = {}

    def ingest_frame(self, session_id: str, build_id: str, frame: str) -> None:
        key = (session_id, build_id)
        if key in self._completed:
            raise AuthoringIngestionError(
                "authoring build is already completed and must be consumed or discarded"
            )
        session = self._sessions.get(key)
        if session is None:
            if len(self._sessions) + len(self._completed) >= self._max_sessions:
                raise AuthoringIngestionError("too many retained authoring ingestion sessions")
            session = _Session(session_id=session_id, build_id=build_id)
            self._sessions[key] = session
        session.ingest(frame)

    def finalize(
        self,
        session_id: str,
        build_id: str,
    ) -> AuthoringIngestionCompletion:
        key = (session_id, build_id)
        session = self._sessions.pop(key, None)
        if session is None:
            raise AuthoringIngestionError("authoring ingestion session does not exist")
        completion = session.finalize()
        self._completed[key] = completion
        return completion

    def cancel(self, session_id: str, build_id: str) -> None:
        key = (session_id, build_id)
        self._sessions.pop(key, None)
        self._completed.pop(key, None)

    def completed(
        self,
        session_id: str,
        build_id: str,
    ) -> AuthoringIngestionCompletion | None:
        return self._completed.get((session_id, build_id))

    def take_document(self, session_id: str, build_id: str) -> DryvIR:
        completion = self._completed.pop((session_id, build_id), None)
        if completion is None:
            raise AuthoringIngestionError("completed authoring document is not available")
        return completion.document
