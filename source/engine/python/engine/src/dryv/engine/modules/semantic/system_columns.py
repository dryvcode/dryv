"""System columns: what fills a field the caller never assigns when a row is created."""

from __future__ import annotations

from typing import Literal

from dryv.engine.contracts.semantic import DryvIR, SchemaField

SystemFill = Literal["uuid", "now", "default"]


def system_fill(ir: DryvIR, field: SchemaField) -> SystemFill | None:
    """How a create fills a `system` field the operation does not assign, or None when nothing can.

    An authored default is used as is; a UUID property gets a generated UUID; an instant property gets the
    current instant. Anything else (a version without a default, say) must be assigned or defaulted explicitly.
    """
    if field.mutation != "system" or field.generated is not None:
        return None
    if field.default is not None:
        return "default"
    ref = field.ref or ""
    primitive = ir.properties.primitives.get(ref.removeprefix("#/properties/primitives/"))
    if getattr(primitive, "format", None) == "uuid":
        return "uuid"
    temporal = ir.properties.temporal.get(ref.removeprefix("#/properties/temporal/"))
    if temporal is not None and temporal.kind == "instant":
        return "now"
    return None
