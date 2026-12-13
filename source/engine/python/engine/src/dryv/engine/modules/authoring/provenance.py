from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .ingestion_error import AuthoringIngestionError


@dataclass(frozen=True, slots=True)
class AuthoringSourceLocation:
    path: str
    line: int | None = None
    column: int | None = None


def record_ref(kind: str, name: str | None) -> str:
    prefixes = {
        "group": "#/groups/",
        "property-enum": "#/properties/enums/",
        "property-composite": "#/properties/composites/",
        "property-literal": "#/properties/literals/",
        "property-union": "#/properties/unions/",
        "property-record": "#/properties/records/",
        "property-tuple": "#/properties/tuples/",
        "property-temporal": "#/properties/temporal/",
        "property-primitive": "#/properties/primitives/",
        "property-generic": "#/properties/generics/",
        "schema": "#/schemas/",
        "query": "#/queries/",
        "expression": "#/expressions/",
        "policy": "#/policies/",
        "failure": "#/failures/",
        "event": "#/events/",
        "operation": "#/operations/",
        "view": "#/views/",
        "workflow": "#/workflows/",
        "surface": "#/surfaces/",
        "theme": "#/themes/",
        "feature": "#/features/",
        "application": "#/applications/",
        "store": "#/stores/",
    }
    if kind == "info":
        return "#/info"
    prefix = prefixes.get(kind)
    if prefix is None or not isinstance(name, str) or not name.strip():
        raise AuthoringIngestionError(f"canonical {kind} record requires a sourceable name")
    return f"{prefix}{name}"


def source_location(value: Any) -> AuthoringSourceLocation | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise AuthoringIngestionError("authoring record source must be an object")
    path = value.get("path")
    if not isinstance(path, str) or not path.strip():
        raise AuthoringIngestionError("authoring record source requires path")
    line = value.get("line")
    column = value.get("column")
    if line is not None and (not isinstance(line, int) or line < 1):
        raise AuthoringIngestionError("authoring record source line must be positive")
    if column is not None and (not isinstance(column, int) or column < 1):
        raise AuthoringIngestionError("authoring record source column must be positive")
    return AuthoringSourceLocation(path=path, line=line, column=column)


def located(path: str, locations: Mapping[str, AuthoringSourceLocation]) -> str:
    """Prefix a diagnostic path with where its record was authored, when that is known.

    Validation reports either ``#/operations/a.b/...`` or ``operations.a.b...``, and record
    names contain dots, so the longest record reference that leads the path wins.
    """

    best: tuple[int, AuthoringSourceLocation] | None = None
    for ref, location in locations.items():
        for form in (ref, ref.removeprefix("#/").replace("/", ".")):
            leads = path == form or path.startswith((f"{form}/", f"{form}.", f"{form}["))
            if leads and (best is None or len(form) > best[0]):
                best = (len(form), location)
    if best is None:
        return path
    location = best[1]
    line = "" if location.line is None else f":{location.line}"
    return f"{location.path}{line}: {path}"
