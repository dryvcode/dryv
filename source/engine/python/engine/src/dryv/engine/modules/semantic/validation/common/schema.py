from __future__ import annotations

from dryv.engine.contracts.semantic import (
    ArrayTypeExpression,
    CompositeField,
    DryvIR,
    GenericDefinitionProperty,
    LengthConstraint,
    NullableTypeExpression,
    ReferenceTypeExpression,
    SchemaField,
    SchemaFieldRef,
    TypeExpression,
)
from dryv.engine.modules.semantic.schemas import effective_field, effective_field_names
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .refs import (
    _child,
    _error,
    _reference_kind,
    _registry_name,
    _schema_field_parts,
)

_effective_field = effective_field
_effective_field_names = effective_field_names


def _array_length(field: SchemaField | CompositeField) -> LengthConstraint | None:
    if field.array is None:
        return None
    if field.array.min is None and field.array.max is None:
        return None
    return LengthConstraint(min=field.array.min, max=field.array.max)


def _field_expression(field: SchemaField | CompositeField) -> TypeExpression:
    if field.kind in {"unknown", "dynamic", "geometry"}:
        raise TypeError(f"intrinsic field target {field.kind!r} has no TypeExpression")
    if field.ref is None:
        raise TypeError(f"{field.kind} field target requires a reference")
    expression = TypeExpression(root=ReferenceTypeExpression(ref=field.ref))
    if field.array is not None:
        expression = TypeExpression(
            root=ArrayTypeExpression(items=expression, length=_array_length(field))
        )
    if field.nullable:
        expression = TypeExpression(root=NullableTypeExpression(value=expression))
    return expression


def _property_exists(ir: DryvIR, kind: str, name: str) -> bool:
    if kind == "primitive":
        return name in ir.properties.primitives
    if kind == "enum":
        return name in ir.properties.enums
    if kind == "composite":
        return name in ir.properties.composites
    if kind == "literal":
        return name in ir.properties.literals
    if kind == "union":
        return name in ir.properties.unions
    if kind == "record":
        return name in ir.properties.records
    if kind == "tuple":
        return name in ir.properties.tuples
    if kind == "generic":
        return name in ir.properties.generics
    if kind == "temporal":
        return name in ir.properties.temporal
    return False


def _validate_field_reference(
    ir: DryvIR,
    field: SchemaField | CompositeField,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    if field.kind in {"unknown", "dynamic", "geometry"}:
        return []
    if field.ref is None:
        return [
            _error(
                "ir.field.invalid_reference",
                f"{field.kind} field requires a reference",
                _child(path, "$ref"),
            )
        ]
    target = _reference_kind(field.ref)
    if target is None:
        return [
            _error(
                "ir.field.invalid_reference",
                f"unsupported field reference {field.ref!r}",
                _child(path, "$ref"),
            )
        ]
    kind, name = target
    actual_kind = "schema" if kind == "schema" else "property"
    if actual_kind != field.kind:
        return [
            _error(
                "ir.field.kind_mismatch",
                f"field kind {field.kind!r} does not match reference {field.ref!r}",
                _child(path, "kind"),
            )
        ]
    exists = name in ir.schemas if kind == "schema" else _property_exists(ir, kind, name)
    if not exists:
        return [
            _error(
                "ir.field.unresolved_reference",
                f"field reference {field.ref!r} does not resolve",
                _child(path, "$ref"),
            )
        ]
    if kind == "generic":
        generic = ir.properties.generics[name]
        if isinstance(generic, GenericDefinitionProperty):
            return [
                _error(
                    "ir.field.generic_unapplied",
                    f"generic property {name!r} cannot be used as a field without application",
                    _child(path, "$ref"),
                )
            ]
    return []


def _field_type(ir: DryvIR, schema_name: str, field_name: str) -> TypeExpression | None:
    field = _effective_field(ir, schema_name, field_name)
    if field is None or field.kind in {"unknown", "dynamic", "geometry"}:
        return None
    return _field_expression(field)


def _field_presence(ir: DryvIR, schema_name: str, field_name: str) -> str | None:
    field = _effective_field(ir, schema_name, field_name)
    if field is None:
        return None
    return "optional" if field.optional else "required"


def _resolve_effective_schema_field_ref(
    ir: DryvIR,
    reference: SchemaFieldRef,
) -> tuple[str, str, SchemaField] | None:
    schema_name = _registry_name(reference.ref, "schemas")
    if schema_name is None:
        return None
    field = _effective_field(ir, schema_name, reference.field)
    if field is None:
        return None
    return schema_name, reference.field, field


def _schema_field_ref_type(ir: DryvIR, reference: SchemaFieldRef) -> TypeExpression | None:
    resolved = _resolve_effective_schema_field_ref(ir, reference)
    if resolved is None:
        return None
    return _field_type(ir, resolved[0], resolved[1])


def _resolve_schema_field(ir: DryvIR, ref: str) -> tuple[str, str, SchemaField] | None:
    parts = _schema_field_parts(ref)
    if parts is None:
        return None
    field = _effective_field(ir, *parts)
    return None if field is None else (parts[0], parts[1], field)


def _root_schema(expression: TypeExpression) -> str | None:
    value = expression.root
    if isinstance(value, NullableTypeExpression):
        return _root_schema(value.value)
    if isinstance(value, ArrayTypeExpression):
        return _root_schema(value.items)
    if isinstance(value, ReferenceTypeExpression):
        return _registry_name(value.ref, "schemas")
    return None
