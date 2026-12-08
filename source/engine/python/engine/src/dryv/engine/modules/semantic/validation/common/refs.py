from __future__ import annotations

import re
from collections.abc import Mapping

from dryv.engine.contracts.semantic import TypeExpression
from dryv.engine.contracts.semantic.foundation.refs import Reference
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

_PATH_PARAMETER = re.compile(r"\{([^{}]+)\}")


def _escape(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def _unescape(value: str) -> str:
    return value.replace("~1", "/").replace("~0", "~")


def _child(path: str, *segments: str) -> str:
    suffix = "/".join(_escape(item) for item in segments)
    return f"{path}/{suffix}" if suffix else path


def _parts(ref: str) -> tuple[str, ...]:
    if not ref.startswith("#/"):
        return ()
    return tuple(_unescape(item) for item in ref[2:].split("/"))


def _registry_name(ref: str, registry: str) -> str | None:
    parts = _parts(ref)
    registry_parts = tuple(registry.split("/"))
    if len(parts) != len(registry_parts) + 1 or parts[: len(registry_parts)] != registry_parts:
        return None
    return parts[-1]


def _schema_field_parts(ref: str) -> tuple[str, str] | None:
    parts = _parts(ref)
    if len(parts) == 4 and parts[0] == "schemas" and parts[2] == "fields":
        return parts[1], parts[3]
    return None


def _error(code: str, message: str, path: str) -> RuntimeIRDiagnostic:
    return RuntimeIRDiagnostic(code=code, message=message, path=path)


def _require(
    reference: Reference,
    registry: Mapping[str, object],
    *,
    registry_name: str,
    kind: str,
    code: str,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    target = _registry_name(reference.ref, registry_name)
    if target is not None and target in registry:
        return []
    return [_error(code, f"{kind} reference {reference.ref!r} does not resolve", path)]


def _reference_kind(ref: str) -> tuple[str, str] | None:
    for kind, registry in (
        ("primitive", "properties/primitives"),
        ("enum", "properties/enums"),
        ("composite", "properties/composites"),
        ("literal", "properties/literals"),
        ("union", "properties/unions"),
        ("record", "properties/records"),
        ("tuple", "properties/tuples"),
        ("generic", "properties/generics"),
        ("temporal", "properties/temporal"),
        ("schema", "schemas"),
    ):
        name = _registry_name(ref, registry)
        if name is not None:
            return kind, name
    return None


def _type_equal(left: TypeExpression, right: TypeExpression) -> bool:
    return left == right or left.model_dump_json(
        by_alias=True, exclude_none=True
    ) == right.model_dump_json(by_alias=True, exclude_none=True)
