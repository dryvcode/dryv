from __future__ import annotations

from dryv.engine.contracts.semantic import (
    ArrayTypeExpression,
    CanonicalValue,
    CompositeField,
    CompositeProperty,
    DryvIR,
    GenericApplicationExpression,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    LengthConstraint,
    LiteralTypeExpression,
    NullableTypeExpression,
    ObjectTypeExpression,
    PrimitiveTypeExpression,
    RecordTypeExpression,
    ReferenceTypeExpression,
    SchemaField,
    TupleTypeExpression,
    TypeExpression,
    TypeParameterExpression,
    UnionProperty,
    UnionTypeExpression,
    ValueUsage,
)
from dryv.engine.contracts.semantic.foundation.refs import Reference
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .primitive_values import _length_matches, _primitive_matches, _primitive_type_matches
from .refs import _child, _error, _reference_kind, _registry_name, _require
from .schema import _effective_field, _effective_field_names, _field_presence
from .temporal import _temporal_matches
from .types import _validate_type


def _strict_equal(left: object, right: object) -> bool:
    return type(left) is type(right) and left == right


def _substitute_type(
    expression: TypeExpression,
    substitutions: dict[str, TypeExpression],
) -> TypeExpression:
    value = expression.root
    if isinstance(value, TypeParameterExpression):
        return substitutions.get(value.name, expression)
    if isinstance(value, ArrayTypeExpression):
        return TypeExpression(
            root=ArrayTypeExpression(
                items=_substitute_type(value.items, substitutions),
                length=value.length,
            )
        )
    if isinstance(value, TupleTypeExpression):
        return TypeExpression(
            root=TupleTypeExpression(
                items=[_substitute_type(item, substitutions) for item in value.items]
            )
        )
    if isinstance(value, RecordTypeExpression):
        return TypeExpression(
            root=RecordTypeExpression(
                keys=_substitute_type(value.keys, substitutions),
                values=_substitute_type(value.values, substitutions),
            )
        )
    if isinstance(value, ObjectTypeExpression):
        return TypeExpression(
            root=ObjectTypeExpression(
                fields={
                    name: _substitute_type(item, substitutions)
                    for name, item in value.fields.items()
                },
                required=value.required,
            )
        )
    if isinstance(value, UnionTypeExpression):
        return TypeExpression(
            root=UnionTypeExpression(
                members=[_substitute_type(item, substitutions) for item in value.members]
            )
        )
    if isinstance(value, NullableTypeExpression):
        return TypeExpression(
            root=NullableTypeExpression(value=_substitute_type(value.value, substitutions))
        )
    if isinstance(value, GenericApplicationExpression):
        return TypeExpression(
            root=GenericApplicationExpression(
                target=value.target,
                arguments=[_substitute_type(item, substitutions) for item in value.arguments],
            )
        )
    return expression


def _matches_generic(
    ir: DryvIR,
    target: str,
    arguments: list[TypeExpression],
    value: CanonicalValue,
    substitutions: dict[str, TypeExpression],
    seen_types: frozenset[str],
) -> bool:
    generic_name = _registry_name(target, "properties/generics")
    if generic_name is None:
        return False
    marker = f"generic:{generic_name}"
    if marker in seen_types:
        return False
    definition = ir.properties.generics.get(generic_name)
    if not isinstance(definition, GenericDefinitionProperty):
        return False
    if len(definition.parameters) != len(arguments):
        return False
    resolved_arguments = [_substitute_type(argument, substitutions) for argument in arguments]
    mapping = {
        parameter.name: argument
        for parameter, argument in zip(
            definition.parameters,
            resolved_arguments,
            strict=True,
        )
    }
    body = _substitute_type(definition.value, mapping)
    return _matches(ir, body, value, substitutions, seen_types | {marker})


def _field_array_length(field: SchemaField | CompositeField) -> LengthConstraint | None:
    if field.array is None or (field.array.min is None and field.array.max is None):
        return None
    return LengthConstraint(min=field.array.min, max=field.array.max)


def _matches_field_target(
    ir: DryvIR,
    field: SchemaField | CompositeField,
    value: CanonicalValue,
    substitutions: dict[str, TypeExpression] | None = None,
    seen_types: frozenset[str] = frozenset(),
) -> bool:
    substitutions = substitutions or {}
    native = value.root
    if native is None and field.nullable:
        return True

    def direct(item: CanonicalValue) -> bool:
        if field.kind == "geometry":
            if field.geometry is None or not isinstance(item.root, dict):
                return False
            shape = item.root.get("type")
            if isinstance(shape, CanonicalValue):
                shape = shape.root
            return isinstance(shape, str) and shape.lower() in (
                {
                    "point",
                    "linestring",
                    "polygon",
                    "multipoint",
                    "multilinestring",
                    "multipolygon",
                    "geometrycollection",
                }
                if field.geometry.shape == "any"
                else {field.geometry.shape}
            )
        if field.kind in {"unknown", "dynamic"}:
            return True
        if field.ref is None:
            return False
        return _matches(
            ir,
            TypeExpression(root=ReferenceTypeExpression(ref=field.ref)),
            item,
            substitutions,
            seen_types,
        )

    if field.array is None:
        return direct(value)
    if not isinstance(native, list) or not _length_matches(_field_array_length(field), len(native)):
        return False
    return all(direct(item) for item in native)


def _union_matches(
    ir: DryvIR,
    union: UnionProperty,
    value: CanonicalValue,
    substitutions: dict[str, TypeExpression],
    seen_types: frozenset[str],
) -> bool:
    native = value.root
    if not isinstance(native, dict):
        return False
    if union.representation != "internal" and set(native) != {union.discriminant, "value"}:
        return False
    tag = native.get(union.discriminant)
    member_name = tag.root if isinstance(tag, CanonicalValue) else tag
    if not isinstance(member_name, str):
        return False
    member = union.members.get(member_name)
    if member is None:
        return False
    payload = (
        {key: value for key, value in native.items() if key != union.discriminant}
        if union.representation == "internal"
        else native["value"]
    )
    if not isinstance(payload, CanonicalValue):
        payload = CanonicalValue.model_validate(payload)
    return _matches(ir, member, payload, substitutions, seen_types)


def _matches(
    ir: DryvIR,
    expression: TypeExpression,
    value: CanonicalValue,
    substitutions: dict[str, TypeExpression] | None = None,
    seen_types: frozenset[str] = frozenset(),
) -> bool:
    substitutions = substitutions or {}
    expr = expression.root
    native = value.root
    if isinstance(expr, PrimitiveTypeExpression):
        return _primitive_type_matches(expr.name, value)
    if isinstance(expr, LiteralTypeExpression):
        return _strict_equal(native, expr.value)
    if isinstance(expr, TypeParameterExpression):
        replacement = substitutions.get(expr.name)
        return replacement is not None and _matches(
            ir, replacement, value, substitutions, seen_types
        )
    if isinstance(expr, NullableTypeExpression):
        return native is None or _matches(ir, expr.value, value, substitutions, seen_types)
    if isinstance(expr, ArrayTypeExpression):
        return (
            isinstance(native, list)
            and _length_matches(expr.length, len(native))
            and all(_matches(ir, expr.items, item, substitutions, seen_types) for item in native)
        )
    if isinstance(expr, TupleTypeExpression):
        return (
            isinstance(native, list)
            and len(native) == len(expr.items)
            and all(
                _matches(ir, item_type, item, substitutions, seen_types)
                for item_type, item in zip(expr.items, native, strict=True)
            )
        )
    if isinstance(expr, RecordTypeExpression):
        return isinstance(native, dict) and all(
            _matches(ir, expr.keys, CanonicalValue(root=key), substitutions, seen_types)
            and _matches(ir, expr.values, item, substitutions, seen_types)
            for key, item in native.items()
        )
    if isinstance(expr, ObjectTypeExpression):
        return (
            isinstance(native, dict)
            and set(expr.required).issubset(native)
            and set(native).issubset(expr.fields)
            and all(
                _matches(ir, expr.fields[name], item, substitutions, seen_types)
                for name, item in native.items()
            )
        )
    if isinstance(expr, UnionTypeExpression):
        return any(
            _matches(ir, member, value, substitutions, seen_types) for member in expr.members
        )
    if isinstance(expr, GenericApplicationExpression):
        return _matches_generic(
            ir,
            expr.target,
            expr.arguments,
            value,
            substitutions,
            seen_types,
        )
    if isinstance(expr, ReferenceTypeExpression):
        target = _reference_kind(expr.ref)
        if target is None:
            return False
        kind, name = target
        marker = f"{kind}:{name}"
        if marker in seen_types:
            return False
        next_seen = seen_types | {marker}
        if kind == "primitive":
            primitive = ir.properties.primitives.get(name)
            return primitive is not None and _primitive_matches(primitive, value)
        if kind == "temporal":
            temporal = ir.properties.temporal.get(name)
            return temporal is not None and _temporal_matches(ir, temporal, value)
        if kind == "enum":
            enum = ir.properties.enums.get(name)
            return enum is not None and any(
                _strict_equal(native, member.value) for member in enum.values.values()
            )
        if kind == "composite":
            composite: CompositeProperty | None = ir.properties.composites.get(name)
            if composite is None or not isinstance(native, dict):
                return False
            field_names = set(composite.fields)
            if not set(native).issubset(field_names):
                return False
            required = {
                field_name for field_name, field in composite.fields.items() if not field.optional
            }
            if not required.issubset(native):
                return False
            return all(
                _matches_field_target(
                    ir,
                    composite.fields[field_name],
                    item,
                    substitutions,
                    next_seen,
                )
                for field_name, item in native.items()
            )
        if kind == "literal":
            literal = ir.properties.literals.get(name)
            return literal is not None and _strict_equal(native, literal.value)
        if kind == "union":
            union = ir.properties.unions.get(name)
            return union is not None and _union_matches(ir, union, value, substitutions, next_seen)
        if kind == "record":
            record = ir.properties.records.get(name)
            return (
                record is not None
                and isinstance(native, dict)
                and all(
                    _matches(
                        ir,
                        record.keys,
                        CanonicalValue(root=key),
                        substitutions,
                        next_seen,
                    )
                    and _matches(ir, record.values, item, substitutions, next_seen)
                    for key, item in native.items()
                )
            )
        if kind == "tuple":
            tuple_property = ir.properties.tuples.get(name)
            return (
                tuple_property is not None
                and isinstance(native, list)
                and len(native) == len(tuple_property.items)
                and all(
                    _matches(ir, item_type, item, substitutions, next_seen)
                    for item_type, item in zip(tuple_property.items, native, strict=True)
                )
            )
        if kind == "generic":
            generic = ir.properties.generics.get(name)
            if not isinstance(generic, GenericApplicationProperty):
                return False
            return _matches_generic(
                ir,
                generic.target,
                generic.arguments,
                value,
                substitutions,
                next_seen,
            )
        if kind == "schema":
            if name not in ir.schemas or not isinstance(native, dict):
                return False
            fields = _effective_field_names(ir, name)
            if not set(native).issubset(fields):
                return False
            required = {
                field_name
                for field_name in fields
                if _field_presence(ir, name, field_name) == "required"
            }
            if not required.issubset(native):
                return False
            for field_name, item in native.items():
                field = _effective_field(ir, name, field_name)
                if field is None or not _matches_field_target(
                    ir, field, item, substitutions, next_seen
                ):
                    return False
            return True
    return False


def _validate_usage(
    ir: DryvIR,
    usage: ValueUsage,
    path: str,
    *,
    allow_inherit_presence: bool = False,
) -> list[RuntimeIRDiagnostic]:
    diagnostics = _validate_type(ir, usage.type, _child(path, "type"))
    if usage.presence == "inherit" and not allow_inherit_presence:
        diagnostics.append(
            _error(
                "ir.usage.presence_inherit_without_origin",
                "presence=inherit requires a canonical origin",
                _child(path, "presence"),
            )
        )
    if usage.default is not None and not _matches(ir, usage.type, usage.default):
        diagnostics.append(
            _error(
                "ir.default.type_mismatch",
                "default value does not conform to the declared canonical type",
                _child(path, "default"),
            )
        )
    return diagnostics


def _validate_field_default(
    ir: DryvIR,
    schema_name: str,
    field_name: str,
    field: SchemaField,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    if field.default is None:
        return []
    effective = _effective_field(ir, schema_name, field_name)
    if (
        effective is not None
        and isinstance(field.default, CanonicalValue)
        and _matches_field_target(ir, effective, field.default)
    ):
        return []
    return [
        _error(
            "ir.default.type_mismatch",
            "default value does not conform to the effective field target",
            _child(path, "default"),
        )
    ]


def _validate_group_reference(
    ir: DryvIR,
    reference: Reference | None,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    if reference is None:
        return []
    return _require(
        reference,
        ir.groups,
        registry_name="groups",
        kind="group",
        code="ir.group.unresolved_reference",
        path=path,
    )
