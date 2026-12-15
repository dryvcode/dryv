from __future__ import annotations

import re

from dryv.engine.contracts.semantic import (
    ArrayTypeExpression,
    DryvIR,
    GenericApplicationExpression,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    LiteralTypeExpression,
    NullableTypeExpression,
    NumberProperty,
    ObjectTypeExpression,
    PrimitiveProperty,
    PrimitiveTypeExpression,
    RecordTypeExpression,
    ReferenceTypeExpression,
    StringProperty,
    TupleTypeExpression,
    TypeExpression,
    TypeParameterExpression,
    UnionTypeExpression,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .refs import _child, _error, _reference_kind, _registry_name

_FORBIDDEN_PATTERN_TOKENS = (
    "(?=",
    "(?!",
    "(?<=",
    "(?<!",
    "(?P<",
    "(?P=",
    "(?>",
    "(?(",
    "\\p{",
    "\\P{",
)
_BACKREFERENCE = re.compile(r"\\[1-9]")

_INTEGER_FORMATS: dict[str, tuple[int, bool]] = {
    "int8": (8, False),
    "int16": (16, False),
    "int32": (32, False),
    "int64": (64, False),
    "uint8": (8, True),
    "uint16": (16, True),
    "uint32": (32, True),
    "uint64": (64, True),
}
_NUMBER_FORMAT_KINDS: dict[str, frozenset[str]] = {
    "positive-integer": frozenset({"integer"}),
    "non-negative-integer": frozenset({"integer"}),
    "negative-integer": frozenset({"integer"}),
    "non-positive-integer": frozenset({"integer"}),
    "port": frozenset({"integer"}),
    "http-status": frozenset({"integer"}),
    "counter": frozenset({"integer"}),
    "money": frozenset({"decimal", "integer"}),
    "float32": frozenset({"float"}),
    "float64": frozenset({"double"}),
    "percentage": frozenset({"number", "decimal", "float", "double"}),
    "probability": frozenset({"number", "decimal", "float", "double"}),
    "ratio": frozenset({"number", "decimal", "float", "double"}),
    "latitude": frozenset({"number", "decimal", "float", "double"}),
    "longitude": frozenset({"number", "decimal", "float", "double"}),
    "rating": frozenset({"number", "integer", "decimal", "float", "double"}),
    "score": frozenset({"number", "integer", "decimal", "float", "double"}),
    "quantity": frozenset({"number", "integer", "decimal", "float", "double"}),
}


def _pattern_error(pattern: str) -> str | None:
    if any(token in pattern for token in _FORBIDDEN_PATTERN_TOKENS) or _BACKREFERENCE.search(
        pattern
    ):
        return "pattern uses a construct outside the portable Dryv regex subset"
    try:
        re.compile(pattern)
    except re.error as exc:
        return f"pattern is not a valid regular expression: {exc}"
    return None


def _range_is(
    value: NumberProperty, minimum: int | float | None, maximum: int | float | None
) -> bool:
    return value.range is not None and value.range.min == minimum and value.range.max == maximum


def _validate_number_format(
    path: str,
    value: NumberProperty,
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    if value.format is None:
        return diagnostics

    integer_shape = _INTEGER_FORMATS.get(value.format)
    if integer_shape is not None:
        bits, unsigned = integer_shape
        if value.kind != "integer" or value.bits != bits or value.unsigned is not unsigned:
            diagnostics.append(
                _error(
                    "ir.primitive.invalid_format_shape",
                    f"format {value.format!r} requires kind='integer', bits={bits}, unsigned={str(unsigned).lower()}",
                    _child(path, "format"),
                )
            )
        return diagnostics

    allowed_kinds = _NUMBER_FORMAT_KINDS.get(value.format)
    if allowed_kinds is not None and value.kind not in allowed_kinds:
        diagnostics.append(
            _error(
                "ir.primitive.invalid_format_shape",
                f"format {value.format!r} is not valid for number kind {value.kind!r}",
                _child(path, "format"),
            )
        )

    required_range: tuple[int | float | None, int | float | None] | None = {
        "positive-integer": (1, None),
        "non-negative-integer": (0, None),
        "negative-integer": (None, -1),
        "non-positive-integer": (None, 0),
        "port": (0, 65535),
        "http-status": (100, 599),
        "percentage": (0, 100),
        "probability": (0, 1),
        "latitude": (-90, 90),
        "longitude": (-180, 180),
        "counter": (0, None),
    }.get(value.format)
    if required_range is not None and not _range_is(value, *required_range):
        diagnostics.append(
            _error(
                "ir.primitive.invalid_format_constraint",
                f"format {value.format!r} requires range min={required_range[0]!r}, max={required_range[1]!r}",
                _child(path, "range"),
            )
        )
    return diagnostics


def _validate_primitive_property(
    name: str,
    value: PrimitiveProperty,
) -> list[RuntimeIRDiagnostic]:
    path = _child("#/properties/primitives", name)
    diagnostics: list[RuntimeIRDiagnostic] = []

    if isinstance(value, StringProperty) and value.pattern is not None:
        for bucket in ("match", "allow", "deny"):
            patterns = getattr(value.pattern, bucket)
            if patterns is None:
                continue
            for index, pattern in enumerate(patterns):
                error = _pattern_error(pattern)
                if error is not None:
                    diagnostics.append(
                        _error(
                            "ir.primitive.invalid_pattern",
                            error,
                            _child(path, "pattern", bucket, str(index)),
                        )
                    )
    if isinstance(value, NumberProperty):
        diagnostics.extend(_validate_number_format(path, value))
    return diagnostics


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


def _property_expression(ir: DryvIR, kind: str, name: str) -> TypeExpression | None:
    if kind == "primitive":
        primitive = ir.properties.primitives.get(name)
        return (
            None
            if primitive is None or primitive.type == "file" or primitive.type == "json"
            else TypeExpression(root=PrimitiveTypeExpression(name=primitive.type))
        )
    if kind == "literal":
        literal = ir.properties.literals.get(name)
        return (
            None
            if literal is None
            else TypeExpression(root=LiteralTypeExpression(value=literal.value))
        )
    if kind == "record":
        record = ir.properties.records.get(name)
        return (
            None
            if record is None
            else TypeExpression(root=RecordTypeExpression(keys=record.keys, values=record.values))
        )
    if kind == "tuple":
        tuple_property = ir.properties.tuples.get(name)
        return (
            None
            if tuple_property is None
            else TypeExpression(root=TupleTypeExpression(items=tuple_property.items))
        )
    if kind == "generic":
        generic = ir.properties.generics.get(name)
        if isinstance(generic, GenericApplicationProperty):
            return TypeExpression(
                root=GenericApplicationExpression(
                    target=generic.target,
                    arguments=generic.arguments,
                )
            )
        return None
    return None


def _validate_type(
    ir: DryvIR,
    expression: TypeExpression,
    path: str,
    scope: frozenset[str] = frozenset(),
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    value = expression.root
    if isinstance(value, (PrimitiveTypeExpression, LiteralTypeExpression)):
        return diagnostics
    if isinstance(value, TypeParameterExpression):
        if value.name not in scope:
            diagnostics.append(
                _error(
                    "ir.type.unbound_parameter",
                    f"type parameter {value.name!r} is not bound in this scope",
                    _child(path, "name"),
                )
            )
        return diagnostics
    if isinstance(value, ReferenceTypeExpression):
        reference_target = _reference_kind(value.ref)
        if reference_target is None:
            return [
                _error(
                    "ir.type.invalid_reference",
                    f"unsupported canonical type reference {value.ref!r}",
                    _child(path, "$ref"),
                )
            ]
        kind, name = reference_target
        exists = name in ir.schemas if kind == "schema" else _property_exists(ir, kind, name)
        if not exists:
            diagnostics.append(
                _error(
                    "ir.type.unresolved_reference",
                    f"type reference {value.ref!r} does not resolve",
                    _child(path, "$ref"),
                )
            )
        elif kind == "generic" and isinstance(
            ir.properties.generics[name], GenericDefinitionProperty
        ):
            diagnostics.append(
                _error(
                    "ir.type.generic_unapplied",
                    f"generic property {name!r} must be used through a generic application",
                    path,
                )
            )
        return diagnostics
    if isinstance(value, ArrayTypeExpression):
        return _validate_type(ir, value.items, _child(path, "items"), scope)
    if isinstance(value, TupleTypeExpression):
        for index, item in enumerate(value.items):
            diagnostics.extend(_validate_type(ir, item, _child(path, "items", str(index)), scope))
        return diagnostics
    if isinstance(value, RecordTypeExpression):
        diagnostics.extend(_validate_type(ir, value.keys, _child(path, "keys"), scope))
        diagnostics.extend(_validate_type(ir, value.values, _child(path, "values"), scope))
        if not _valid_record_key(ir, value.keys):
            diagnostics.append(
                _error(
                    "ir.type.invalid_record_key",
                    "record key must be a string or number primitive",
                    _child(path, "keys"),
                )
            )
        return diagnostics
    if isinstance(value, ObjectTypeExpression):
        for field_name, item in value.fields.items():
            diagnostics.extend(_validate_type(ir, item, _child(path, "fields", field_name), scope))
        return diagnostics
    if isinstance(value, UnionTypeExpression):
        for index, item in enumerate(value.members):
            diagnostics.extend(_validate_type(ir, item, _child(path, "members", str(index)), scope))
        return diagnostics
    if isinstance(value, NullableTypeExpression):
        if isinstance(value.value.root, NullableTypeExpression):
            diagnostics.append(
                _error(
                    "ir.type.redundant_nullable",
                    "nullable type must not directly wrap another nullable type",
                    path,
                )
            )
        diagnostics.extend(_validate_type(ir, value.value, _child(path, "value"), scope))
        return diagnostics
    if isinstance(value, GenericApplicationExpression):
        generic_target = _registry_name(value.target, "properties/generics")
        generic = None if generic_target is None else ir.properties.generics.get(generic_target)
        if not isinstance(generic, GenericDefinitionProperty):
            diagnostics.append(
                _error(
                    "ir.type.unresolved_generic",
                    f"generic target {value.target!r} does not resolve to a generic definition",
                    _child(path, "$ref"),
                )
            )
        elif len(value.arguments) != len(generic.parameters):
            diagnostics.append(
                _error(
                    "ir.type.generic_arity",
                    f"generic property {generic_target!r} expects {len(generic.parameters)} argument(s), received {len(value.arguments)}",
                    _child(path, "arguments"),
                )
            )
        for index, item in enumerate(value.arguments):
            diagnostics.extend(
                _validate_type(ir, item, _child(path, "arguments", str(index)), scope)
            )
    return diagnostics


def _valid_record_key(ir: DryvIR, expression: TypeExpression) -> bool:
    value = expression.root
    if isinstance(value, PrimitiveTypeExpression):
        return value.name in {"string", "number"}
    if isinstance(value, ReferenceTypeExpression):
        reference_target = _reference_kind(value.ref)
        if reference_target is None or reference_target[0] != "primitive":
            return False
        primitive = ir.properties.primitives.get(reference_target[1])
        return primitive is not None and primitive.type in {"string", "number"}
    return False


def _validate_type_cycles(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []

    def report(origin: str, stack: tuple[str, ...], target: str) -> None:
        diagnostics.append(
            _error(
                "ir.type.unproductive_cycle",
                "reusable property cycle has no structural guard: " + " -> ".join((*stack, target)),
                origin,
            )
        )

    def visit_property(
        kind: str,
        name: str,
        origin: str,
        stack: tuple[str, ...],
        guarded: bool,
    ) -> None:
        marker = f"{kind}:{name}"
        if marker in stack:
            if not guarded:
                report(origin, stack, marker)
            return
        next_stack = (*stack, marker)
        expression = _property_expression(ir, kind, name)
        if expression is not None:
            visit(expression, origin, next_stack, guarded)
            return
        if kind == "generic":
            generic = ir.properties.generics.get(name)
            if isinstance(generic, GenericDefinitionProperty):
                visit(generic.value, origin, next_stack, guarded)
            return
        if kind == "union":
            union = ir.properties.unions.get(name)
            if union is not None:
                for member in union.members.values():
                    visit(member, origin, next_stack, guarded)
            return
        if kind == "composite":
            composite = ir.properties.composites.get(name)
            if composite is not None:
                for field in composite.fields.values():
                    if field.ref is not None:
                        visit(
                            TypeExpression(root=ReferenceTypeExpression(ref=field.ref)),
                            origin,
                            next_stack,
                            True,
                        )
            return
        if kind == "temporal":
            temporal = ir.properties.temporal.get(name)
            if temporal is not None and temporal.point is not None:
                target = _registry_name(temporal.point.ref, "properties/temporal")
                if target is not None:
                    visit_property("temporal", target, origin, next_stack, False)

    def visit(
        expression: TypeExpression,
        origin: str,
        stack: tuple[str, ...],
        guarded: bool,
    ) -> None:
        value = expression.root
        if isinstance(value, ReferenceTypeExpression):
            reference_target = _reference_kind(value.ref)
            if reference_target is not None and reference_target[0] != "schema":
                visit_property(
                    reference_target[0],
                    reference_target[1],
                    origin,
                    stack,
                    guarded,
                )
            return
        if isinstance(value, GenericApplicationExpression):
            generic_name = _registry_name(value.target, "properties/generics")
            if generic_name is not None:
                visit_property("generic", generic_name, origin, stack, guarded)
            for item in value.arguments:
                visit(item, origin, stack, guarded)
            return
        if isinstance(value, ArrayTypeExpression):
            visit(value.items, origin, stack, True)
        elif isinstance(value, TupleTypeExpression):
            for item in value.items:
                visit(item, origin, stack, True)
        elif isinstance(value, RecordTypeExpression):
            visit(value.keys, origin, stack, True)
            visit(value.values, origin, stack, True)
        elif isinstance(value, ObjectTypeExpression):
            for item in value.fields.values():
                visit(item, origin, stack, True)
        elif isinstance(value, UnionTypeExpression):
            for item in value.members:
                visit(item, origin, stack, guarded)
        elif isinstance(value, NullableTypeExpression):
            visit(value.value, origin, stack, guarded)

    registries = (
        ("literal", "literals", ir.properties.literals),
        ("union", "unions", ir.properties.unions),
        ("record", "records", ir.properties.records),
        ("tuple", "tuples", ir.properties.tuples),
        ("generic", "generics", ir.properties.generics),
        ("temporal", "temporal", ir.properties.temporal),
    )
    for kind, registry_name, registry in registries:
        for name in registry:
            origin = _child("#/properties", registry_name, name)
            visit_property(kind, name, origin, (), False)

    unique = {(item.code, item.path, item.message): item for item in diagnostics}
    return list(unique.values())
