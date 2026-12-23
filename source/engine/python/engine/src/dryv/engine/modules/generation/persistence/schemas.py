from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import (
    CheckPlan,
    FailurePlan,
    FieldPlan,
    SchemaPlan,
)
from dryv.engine.contracts.semantic import (
    BooleanProperty,
    DryvIR,
    NumberProperty,
    SchemaField,
    StringProperty,
)
from dryv.engine.contracts.semantic.definitions.properties import JsonProperty
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.modules.generation.planning.resolution.naming import name_variants
from dryv.engine.modules.semantic.schemas import (
    effective_fields,
    effective_invariants,
    effective_storage_namespace,
)

from .rules import rule_plan

INVALID = FailurePlan(code="validation_error", message="The value failed validation.", status=422)


def field_plan(ir: DryvIR, name: str, field: SchemaField) -> FieldPlan:
    result = FieldPlan(
        name=name,
        column=name,
        column_snake=name_variants(name).snake,
        scalar="json",
        optional=bool(field.optional),
        nullable=bool(field.nullable),
        array=field.array is not None,
        min_items=None if field.array is None else field.array.min,
        max_items=None if field.array is None else field.array.max,
    )
    if field.kind == "geometry":
        return result.model_copy(update={"scalar": "geometry", "geometry": field.geometry})
    if field.kind == "schema":
        return result.model_copy(update={"scalar": "schema", "schema_id": field.ref})
    ref = field.ref or ""
    if ref.startswith("#/properties/primitives/"):
        prop = ir.properties.primitives[ref.removeprefix("#/properties/primitives/")]
        if isinstance(prop, StringProperty):
            result = result.model_copy(
                update={"scalar": "uuid" if prop.format == "uuid" else "string"}
            )
            if prop.length:
                result = result.model_copy(
                    update={
                        "min_length": prop.length.exact
                        if prop.length.exact is not None
                        else prop.length.min,
                        "max_length": prop.length.exact
                        if prop.length.exact is not None
                        else prop.length.max,
                    }
                )
            if prop.pattern:
                result = result.model_copy(
                    update={
                        "patterns": prop.pattern.match or [],
                        "allow": prop.pattern.allow or [],
                        "deny": prop.pattern.deny or [],
                        "starts": prop.pattern.starts or [],
                        "ends": prop.pattern.ends or [],
                    }
                )
            if prop.format == "json":
                # A JSON value travels as its JSON text; the runtime reads it back with ::text and writes it with ::jsonb.
                result = result.model_copy(update={"scalar": "json"})
            elif prop.format not in {None, "uuid", "email", "slug", "url"}:
                raise ValueError(
                    f"persistence validation does not support string format {prop.format}"
                )
            patterns = {
                "email": r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
                "slug": r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
                "url": r"^[a-zA-Z][a-zA-Z0-9+.-]*://\S+$",
            }
            if prop.format in patterns:
                result = result.model_copy(
                    update={"patterns": [*result.patterns, patterns[prop.format]]}
                )
        elif isinstance(prop, NumberProperty):
            if prop.kind == "decimal":
                raise ValueError(
                    "exact decimal persistence needs a matching Rust decimal model mapping"
                )
            result = result.model_copy(
                update={
                    "scalar": "integer" if prop.kind == "integer" else "float",
                    "minimum": None
                    if prop.range is None or prop.range.min is None
                    else float(prop.range.min),
                    "maximum": None
                    if prop.range is None or prop.range.max is None
                    else float(prop.range.max),
                    "multiple_of": None if prop.multiple_of is None else float(prop.multiple_of),
                }
            )
        elif isinstance(prop, BooleanProperty):
            result = result.model_copy(update={"scalar": "boolean"})
        elif isinstance(prop, JsonProperty):
            result = result.model_copy(update={"scalar": "json"})
    elif ref.startswith("#/properties/enums/"):
        enum = ir.properties.enums[ref.removeprefix("#/properties/enums/")]
        result = result.model_copy(
            update={
                "scalar": "boolean"
                if all(isinstance(item.value, bool) for item in enum.values.values())
                else "integer"
                if all(
                    isinstance(item.value, int) and not isinstance(item.value, bool)
                    for item in enum.values.values()
                )
                else "float"
                if all(
                    isinstance(item.value, (int, float)) and not isinstance(item.value, bool)
                    for item in enum.values.values()
                )
                else "string",
                "values": [CanonicalValue(root=item.value) for item in enum.values.values()],
            }
        )
    elif ref.startswith("#/properties/temporal/"):
        temporal = ir.properties.temporal[ref.removeprefix("#/properties/temporal/")]
        if field.array is not None:
            raise ValueError(
                f"persistence execution does not support temporal collection {name!r} ({ref})"
            )
        if temporal.kind not in {"instant", "date"}:
            raise ValueError(
                f"persistence execution does not yet support temporal kind {temporal.kind}"
            )
        result = result.model_copy(
            update={"scalar": temporal.kind, "precision": temporal.precision}
        )
    elif ref.startswith(
        (
            "#/properties/records/",
            "#/properties/composites/",
            "#/properties/unions/",
            "#/properties/tuples/",
            "#/properties/generics/",
            "#/properties/literals/",
        )
    ):
        pass
    elif field.kind not in {"unknown", "dynamic"}:
        raise ValueError(f"persistence execution does not support {ref}")
    if field.default is not None and not isinstance(field.default, CanonicalValue):
        raise ValueError("computed field defaults require an explicit generation mapping")
    if isinstance(field.default, CanonicalValue):
        result = result.model_copy(update={"default": field.default})
    return result


def schema_plan(ir: DryvIR, name: str) -> SchemaPlan:
    schema = ir.schemas[name]
    storage = None if schema.facets is None else schema.facets.storage
    return SchemaPlan(
        id=f"#/schemas/{name}",
        namespace=effective_storage_namespace(ir, name),
        table=None if storage is None else storage.name,
        fields=[field_plan(ir, key, value) for key, value in effective_fields(ir, name)],
        checks=[
            CheckPlan(
                rule=rule_plan(ir, item.rule),
                failure=INVALID.model_copy(update={"message": item.message or item.name}),
            )
            for item in effective_invariants(ir, name)
        ],
    )
