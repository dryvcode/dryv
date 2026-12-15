"""Lower supported field constraints to named checks without dropping bounds."""

from __future__ import annotations

from dryv.engine.contracts.generation.migrations.checks import (
    CheckNode,
    CheckOperator,
    CheckSnapshot,
    supported_ascii_pattern,
)
from dryv.engine.contracts.semantic import DryvIR, NumberProperty, StringProperty
from dryv.engine.contracts.semantic.definitions.schemas import SchemaField
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue

from .checks import literal, normalize_rule
from .snapshot_names import constraint_name


def _operation(operator: CheckOperator, *children: CheckNode) -> CheckNode:
    return CheckNode(kind="operation", operator=operator, children=list(children))


def _bounds(
    subject: CheckNode, lower: int | float | None, upper: int | float | None
) -> list[CheckNode]:
    checks: list[CheckNode] = []
    if lower is not None:
        checks.append(
            _operation("greater-than-or-equal", subject, literal(CanonicalValue(root=lower)))
        )
    if upper is not None:
        checks.append(
            _operation("less-than-or-equal", subject, literal(CanonicalValue(root=upper)))
        )
    return checks


def _text(field: CheckNode, prop: StringProperty) -> list[CheckNode]:
    checks: list[CheckNode] = []
    if prop.format == "uuid" and (prop.length or prop.pattern):
        raise ValueError("length and pattern constraints on UUIDs require a text representation")
    if length := prop.length:
        size = _operation("character-count", field)
        if length.exact is not None:
            checks.append(_operation("equal", size, literal(CanonicalValue(root=length.exact))))
        else:
            checks.extend(_bounds(size, length.min, length.max))
    if pattern := prop.pattern:
        if (
            not pattern.match
            or len(pattern.match) != 1
            or any((pattern.starts, pattern.ends, pattern.allow, pattern.deny))
            or not supported_ascii_pattern(pattern.match[0])
        ):
            raise ValueError("pattern requires a reviewed PostgreSQL mapping")
        checks.append(_operation("matches", field, literal(CanonicalValue(root=pattern.match[0]))))
    return checks


def field_check(ir: DryvIR, schema: str, name: str, field: SchemaField) -> CheckSnapshot | None:
    """One deterministic constraint per column. Nullable values bypass only this check."""
    ref = field.ref or ""
    prop = ir.properties.primitives.get(ref.removeprefix("#/properties/primitives/"))
    column = CheckNode(kind="field", field=name)
    checks: list[CheckNode] = []
    if field.array is not None:
        enum = ir.properties.enums.get(ref.removeprefix("#/properties/enums/"))
        if (
            not ref.startswith("#/properties/enums/")
            or enum is None
            or not all(isinstance(entry.value, str) for entry in enum.values.values())
        ):
            raise ValueError("supply a reviewed storage mapping for non-scalar fields")
        members = [
            literal(CanonicalValue(root=item.value)) for _, item in sorted(enum.values.items())
        ]
        checks.append(_operation("enum-array", column, *members))
        checks.extend(
            _bounds(_operation("element-count", column), field.array.min, field.array.max)
        )
    elif ref.startswith("#/properties/enums/"):
        enum = ir.properties.enums[ref.removeprefix("#/properties/enums/")]
        choices = [
            _operation("equal", column, literal(CanonicalValue(root=item.value)))
            for _, item in sorted(enum.values.items())
        ]
        if field.nullable or field.optional:
            choices.append(_operation("equal", column, literal(None)))
        return CheckSnapshot(
            name=constraint_name("enum", f"{schema}.{name}"),
            rule=normalize_rule(choices[0] if len(choices) == 1 else _operation("or", *choices)),
        )
    elif isinstance(prop, StringProperty):
        checks = _text(column, prop)
    elif isinstance(prop, NumberProperty) and prop.kind == "integer" and prop.range is not None:
        checks = _bounds(column, prop.range.min, prop.range.max)
    if not checks:
        return None
    rule = checks[0] if len(checks) == 1 else _operation("and", *checks)
    if field.nullable or field.optional:
        rule = _operation("or", _operation("equal", column, literal(None)), rule)
    return CheckSnapshot(
        name=constraint_name("field", f"{schema}.{name}"),
        rule=normalize_rule(rule),
    )
