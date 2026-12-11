from __future__ import annotations

from dryv.engine.contracts.semantic import (
    ArrayTypeExpression,
    Dependency,
    GenericApplicationExpression,
    NullableTypeExpression,
    ObjectTypeExpression,
    RecordTypeExpression,
    ReferenceTypeExpression,
    TupleTypeExpression,
    TypeExpression,
    UnionTypeExpression,
)


def _type_targets(expression: TypeExpression) -> list[str]:
    value = expression.root
    if isinstance(value, ReferenceTypeExpression):
        return [value.ref]
    if isinstance(value, ArrayTypeExpression):
        return _type_targets(value.items)
    if isinstance(value, TupleTypeExpression):
        return [target for item in value.items for target in _type_targets(item)]
    if isinstance(value, RecordTypeExpression):
        return [*_type_targets(value.keys), *_type_targets(value.values)]
    if isinstance(value, ObjectTypeExpression):
        return [target for item in value.fields.values() for target in _type_targets(item)]
    if isinstance(value, UnionTypeExpression):
        return [target for item in value.members for target in _type_targets(item)]
    if isinstance(value, NullableTypeExpression):
        return _type_targets(value.value)
    if isinstance(value, GenericApplicationExpression):
        return [
            value.target,
            *[target for item in value.arguments for target in _type_targets(item)],
        ]
    return []


def _add_type_dependencies(
    dependencies: list[Dependency], source: str, expression: TypeExpression
) -> None:
    for target in _type_targets(expression):
        dependencies.append(Dependency(source=source, target=target, reason="type"))
