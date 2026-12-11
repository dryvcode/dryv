"""Explicit schema value requirements, independent of storage constraints."""

from dataclasses import dataclass

from dryv.author.contracts import SchemaFieldState, SchemaInvariantState, SchemaState
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.modules.behavior.handles import Expression
from dryv.author.modules.foundation.contexts import Context, ObjectSlot, ScalarSlot, slots
from dryv.author.modules.schema.fields import Composite, ProjectionSchema, Schema, fields_of
from dryv.author.modules.schema.schemas import schema as declaration


@dataclass(frozen=True)
class Invariant:
    name: str
    rule: Expression[Context]
    message: str | None = None
    description: str | None = None


def satisfies(actual: SchemaFieldState, required: SchemaFieldState) -> bool:
    if (
        actual.kind != required.kind
        or actual.ref != required.ref
        or actual.geometry != required.geometry
        or (actual.optional and not required.optional)
        or (actual.nullable and not required.nullable)
    ):
        return False
    if actual.array is None or required.array is None:
        return actual.array is required.array
    return (actual.array.min or 0) >= (required.array.min or 0) and (
        required.array.max is None
        or (actual.array.max is not None and actual.array.max <= required.array.max)
    )


def require_shape(schema: type[Schema], shape: type[Schema]) -> None:
    fields = fields_of(schema)
    for name, requirement in fields_of(shape).items():
        actual = fields.get(name)
        if actual is None or not satisfies(actual.spec.to_state(), requirement.spec.to_state()):
            raise AuthoringError(
                f"Invariant value contract field {name!r} is not satisfied by schema {schema.__name__}"
            )


def local_invariants(
    schema: type[Schema], state: SchemaState
) -> tuple[SchemaInvariantState, ...] | None:
    if "invariants" not in vars(schema):
        return state.invariants
    local = declaration()
    for value in schema.invariants():
        owners: set[type[Schema]] = set(schema.__mro__)
        for slot in slots(value.rule.context).values():
            if slot.name == "value" and isinstance(slot, ScalarSlot):
                shape = slot.value._shape
                if shape is not None and issubclass(shape, Composite):
                    require_shape(schema, shape)
                    owners.update(shape.__mro__)
            if (
                slot.name == "value"
                and isinstance(slot, ObjectSlot)
                and (
                    isinstance(slot.schema, ProjectionSchema) or not issubclass(schema, slot.schema)
                )
            ):
                raise AuthoringError("Invariant value context belongs to a different schema")
        if any(source.owner not in owners for source in value.rule._sources):
            raise AuthoringError("Invariant expression source belongs to a different schema")
        local.invariant(
            value.name, value.rule.ref, message=value.message, description=value.description
        )
    return local.to_state().invariants
