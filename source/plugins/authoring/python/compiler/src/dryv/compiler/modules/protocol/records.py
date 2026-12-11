from __future__ import annotations

from collections.abc import Mapping
from typing import cast

from dryv.author.contracts import AuthorState, SourceLocation

from dryv.compiler.contracts.protocol import (
    CanonicalPayload,
    CanonicalRecord,
    CanonicalRecordKind,
    ProtocolSourceLocation,
)
from dryv.compiler.modules.lowering.encode import JsonValue


def _protocol_source(source: SourceLocation) -> ProtocolSourceLocation:
    return ProtocolSourceLocation(path=source.path, line=source.line, column=source.column)


def _origins(state: AuthorState | None) -> dict[str, dict[str, SourceLocation]]:
    """Origins keyed by record kind, then canonical registry name."""

    result: dict[str, dict[str, SourceLocation]] = {}
    if state is None:
        return result
    for group in state.groups:
        if group.origin is not None:
            result.setdefault("group", {})[group.name] = group.origin
    for item in state.declarations:
        if item.origin is not None:
            result.setdefault(item.registry, {})[f"{item.group}.{item.name}"] = item.origin
    return result


def _append(
    target: list[CanonicalRecord],
    kind: CanonicalRecordKind,
    values: Mapping[str, CanonicalPayload],
    origins: Mapping[str, SourceLocation],
    fallback: ProtocolSourceLocation,
) -> None:
    for name in sorted(values):
        source = origins.get(name)
        target.append(
            CanonicalRecord(
                kind=kind,
                name=name,
                value=values[name],
                source=_protocol_source(source) if source is not None else fallback,
            )
        )


def _registry(document: Mapping[str, JsonValue], *path: str) -> dict[str, CanonicalPayload]:
    current: JsonValue = dict(document)
    for key in path:
        current = current.get(key, {}) if isinstance(current, dict) else {}
    return cast(dict[str, CanonicalPayload], current if isinstance(current, dict) else {})


def records_from_document(
    document: Mapping[str, JsonValue],
    *,
    source_path: str,
    state: AuthorState | None = None,
) -> tuple[CanonicalRecord, ...]:
    """Canonical records for every registry entry of a compiled IR document."""

    origins = _origins(state)
    fallback = ProtocolSourceLocation(path=source_path)
    info_origin = None if state is None else state.info_origin
    info_source = _protocol_source(info_origin) if info_origin is not None else fallback
    info = cast(CanonicalPayload, document["info"])
    records = [CanonicalRecord(CanonicalRecordKind.INFO, None, info, info_source)]
    kinds = CanonicalRecordKind
    _append(records, kinds.GROUP, _registry(document, "groups"), origins.get("group", {}), fallback)
    for kind, path, registry in (
        (kinds.PRIMITIVE_PROPERTY, ("properties", "primitives"), "primitives"),
        (kinds.ENUM_PROPERTY, ("properties", "enums"), "enums"),
        (kinds.COMPOSITE_PROPERTY, ("properties", "composites"), "composites"),
        (kinds.LITERAL_PROPERTY, ("properties", "literals"), "literals"),
        (kinds.UNION_PROPERTY, ("properties", "unions"), "unions"),
        (kinds.RECORD_PROPERTY, ("properties", "records"), "records"),
        (kinds.TUPLE_PROPERTY, ("properties", "tuples"), "tuples"),
        (kinds.GENERIC_PROPERTY, ("properties", "generics"), "generics"),
        (kinds.TEMPORAL_PROPERTY, ("properties", "temporal"), "temporal"),
        (kinds.QUERY, ("queries",), "queries"),
        (kinds.SCHEMA, ("schemas",), "schemas"),
        (kinds.EXPRESSION, ("expressions",), "expressions"),
        (kinds.POLICY, ("policies",), "policies"),
        (kinds.FAILURE, ("failures",), "failures"),
        (kinds.EVENT, ("events",), "events"),
        (kinds.OPERATION, ("operations",), "operations"),
        (kinds.VIEW, ("views",), "views"),
        (kinds.WORKFLOW, ("workflows",), "workflows"),
        (kinds.SURFACE, ("surfaces",), "surfaces"),
        (kinds.THEME, ("themes",), "themes"),
        (kinds.FEATURE, ("features",), "features"),
        (kinds.STORE, ("stores",), "stores"),
        (kinds.APPLICATION, ("applications",), "applications"),
    ):
        _append(records, kind, _registry(document, *path), origins.get(registry, {}), fallback)
    return tuple(records)
