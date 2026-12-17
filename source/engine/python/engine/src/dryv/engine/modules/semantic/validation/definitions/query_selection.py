"""Query predicates, ordering, aggregates, selections and stored expressions."""

from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import RulePlan
from dryv.engine.contracts.semantic import BooleanProperty, DryvIR, NumberProperty, StringProperty
from dryv.engine.contracts.semantic.definitions.queries import (
    LIST_OPERATORS,
    TEXT_MATCH_OPERATORS,
    Query,
    QueryAggregateSelection,
    QueryColumn,
    QueryComparison,
    QueryCountSelection,
    QueryExistsSelection,
    QueryExpressionSelection,
    QueryFieldSelection,
    QueryOrder,
    QueryPredicate,
    QuerySelection,
    leaf_conditions,
)
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef
from dryv.engine.modules.semantic.query_paths import resolve_query_column, resolve_query_path
from dryv.engine.modules.semantic.validation.common import _registry_name

from .query_paging import primitive, validate_constant
from .schema_storage import effective_primary_key


def validate_predicates(
    ir: DryvIR, query: Query, root: str, predicates: list[QueryPredicate]
) -> None:
    for predicate in leaf_conditions(predicates):
        _, field = resolve_query_column(ir, root, predicate.column)
        if isinstance(predicate, QueryComparison) and predicate.constant is not None:
            validate_constant(ir, field.ref, predicate.constant)
        elif isinstance(predicate, QueryComparison):
            assert predicate.parameter is not None
            parameter = query.parameters.get(predicate.parameter)
            if parameter is None or field.ref != parameter.value.ref:
                raise ValueError(
                    f"parameter {predicate.parameter!r} must have the column's property type"
                )
            if (predicate.operator in LIST_OPERATORS) != (parameter.array is True):
                raise ValueError(
                    f"parameter {predicate.parameter!r} is a list exactly when the operator is in or not-in"
                )
            if predicate.operator in TEXT_MATCH_OPERATORS and not isinstance(
                primitive(ir, parameter.value.ref), StringProperty
            ):
                raise ValueError(f"{predicate.operator} requires a string property")


def validate_order(
    ir: DryvIR, schema: str, order: list[QueryOrder], *, stable: bool, subject: str
) -> None:
    """Check an ordering. `subject` names where it sits so the error points at the right place."""
    for item in order:
        resolve_query_column(ir, schema, item.column)
    if stable:
        key = effective_primary_key(ir, schema)
        ordered = {item.column.field.field for item in order if not item.column.path}
        if not key or not set(key) <= ordered:
            declared = ", ".join(key) if key else "none declared"
            raise ValueError(
                f"stable ordering for {subject} (schema {schema}) must include its primary key ({declared})"
            )


def validate_aggregate(ir: DryvIR, selection: QueryAggregateSelection, target: str) -> None:
    _, field = resolve_query_column(ir, target, QueryColumn(field=selection.field))
    if field.sensitive:
        raise ValueError(f"sensitive field cannot be aggregated: {selection.field.field!r}")
    field_ref = field.ref or ""
    column = primitive(ir, field_ref)
    if selection.function in ("sum", "average"):
        if not isinstance(column, NumberProperty):
            raise ValueError(f"{selection.function} requires a number field")
        if not isinstance(primitive(ir, selection.value.ref), NumberProperty):
            raise ValueError(f"{selection.function} requires a number property for its result")
    else:
        if selection.value.ref != field_ref:
            raise ValueError(f"{selection.function} must use the field's own property")
        if column is None and not field_ref.startswith("#/properties/temporal/"):
            raise ValueError(f"{selection.function} requires a number, string or temporal field")


def validate_selection(
    ir: DryvIR, query: Query, root: str, select: dict[str, QuerySelection]
) -> None:
    for alias, selection in select.items():
        if not alias.isidentifier():
            raise ValueError(f"invalid query output name {alias!r}")
        if isinstance(selection, QueryExpressionSelection):
            validate_query_expression(ir, root, selection.rule, selection.value.ref)
            continue
        if isinstance(selection, QueryFieldSelection):
            _, field = resolve_query_column(ir, root, selection.column, allow_array=True)
            if field.sensitive:
                raise ValueError(f"sensitive field cannot be selected as {alias!r}")
            continue
        target = resolve_query_path(ir, root, selection.path)
        if isinstance(selection, QueryCountSelection):
            number = primitive(ir, selection.value.ref)
            if (
                not isinstance(number, NumberProperty)
                or number.kind != "integer"
                or number.bits != 64
                or number.unsigned
                or number.range is None
                or number.range.min != 0
                or number.range.max is not None
            ):
                raise ValueError(
                    "count requires a signed 64-bit integer property with minimum zero"
                )
            validate_predicates(ir, query, target.schema, selection.where)
        elif isinstance(selection, QueryAggregateSelection):
            validate_aggregate(ir, selection, target.schema)
            validate_predicates(ir, query, target.schema, selection.where)
        elif isinstance(selection, QueryExistsSelection):
            if not isinstance(
                ir.properties.primitives.get(
                    _registry_name(selection.value.ref, "properties/primitives") or ""
                ),
                BooleanProperty,
            ):
                raise ValueError("exists requires a boolean property")
            validate_predicates(ir, query, target.schema, selection.where)
        else:
            validate_order(
                ir,
                target.schema,
                selection.order,
                stable=target.many,
                subject=f"related selection {alias!r}",
            )
            validate_selection(ir, query, target.schema, selection.select)


def validate_query_expression(
    ir: DryvIR, root: str, rule: ExpressionRef, expected: str | None
) -> None:
    from dryv.engine.contracts.semantic.definitions.types import (
        ReferenceTypeExpression,
        TypeExpression,
    )
    from dryv.engine.modules.generation.persistence.rules import rule_plan
    from dryv.engine.modules.semantic.schemas import effective_field
    from dryv.engine.modules.semantic.validation.common.expressions import (
        infer_expression,
        result_compatible_with_type,
    )

    schema_type = TypeExpression(root=ReferenceTypeExpression(ref=f"#/schemas/{root}"))
    inferred = infer_expression(ir, rule, {"record": schema_type, "schema": schema_type})
    if (expected is None and inferred.kind != "boolean") or (
        expected is not None
        and not result_compatible_with_type(
            ir, inferred, TypeExpression(root=ReferenceTypeExpression(ref=expected))
        )
    ):
        raise ValueError("query expression result does not match its declared type")

    def inspect(node: RulePlan) -> None:
        if node.kind == "context":
            if node.context not in {"schema", "record"} or not node.path:
                raise ValueError("stored query expressions require local record fields")
            field = effective_field(ir, root, node.path[0])
            if (
                field is None
                or field.sensitive
                or (field.policy is not None and field.policy.read is not None)
            ):
                raise ValueError(
                    "query expressions cannot bypass sensitive-field/read-policy protection"
                )
        for child in node.children:
            inspect(child)

    inspect(rule_plan(ir, rule))
