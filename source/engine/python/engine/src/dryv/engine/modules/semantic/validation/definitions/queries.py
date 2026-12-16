from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import RulePlan
from dryv.engine.contracts.semantic import (
    BooleanProperty,
    DryvIR,
    NumberProperty,
    Operation,
    StringProperty,
)
from dryv.engine.contracts.semantic.behavior.operations import QueryInputBinding
from dryv.engine.contracts.semantic.definitions.queries import (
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
    QueryRelatedSelection,
    QuerySelection,
    leaf_conditions,
)
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef, SchemaFieldRef
from dryv.engine.modules.semantic.operations import guaranteed_policies, operation_input_field
from dryv.engine.modules.semantic.query_paths import (
    entered_schema,
    is_query_entity,
    query_relations,
    resolve_query_column,
    resolve_query_path,
)
from dryv.engine.modules.semantic.schemas import (
    effective_fields,
    effective_storage_store,
    query_result_children,
    query_result_selection,
    soft_delete_marker,
)
from dryv.engine.modules.semantic.transactions import (
    validate_transaction,
    validate_transaction_operation,
)
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _registry_name,
    _validate_group_reference,
)
from dryv.engine.modules.semantic.validation.common.refs import _reference_kind
from dryv.engine.modules.semantic.validation.common.schema import _property_exists
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .query_paging import primitive, validate_constant, validate_keyset
from .query_rules import unique_sets, validate_absent
from .query_search import search_columns, validate_facet_output, validate_full_text
from .schema_storage import effective_primary_key


def _validate_predicates(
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
            if predicate.operator in TEXT_MATCH_OPERATORS and not isinstance(
                primitive(ir, parameter.value.ref), StringProperty
            ):
                raise ValueError(f"{predicate.operator} requires a string property")


def _validate_order(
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


def _validate_aggregate(ir: DryvIR, selection: QueryAggregateSelection, target: str) -> None:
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


def _validate_selection(
    ir: DryvIR, query: Query, root: str, select: dict[str, QuerySelection]
) -> None:
    for alias, selection in select.items():
        if not alias.isidentifier():
            raise ValueError(f"invalid query output name {alias!r}")
        if isinstance(selection, QueryExpressionSelection):
            validate_query_expression(ir, root, selection.rule, selection.value.ref)
            continue
        if isinstance(selection, QueryFieldSelection):
            _, field = resolve_query_column(ir, root, selection.column)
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
            _validate_predicates(ir, query, target.schema, selection.where)
        elif isinstance(selection, QueryAggregateSelection):
            _validate_aggregate(ir, selection, target.schema)
            _validate_predicates(ir, query, target.schema, selection.where)
        elif isinstance(selection, QueryExistsSelection):
            if not isinstance(
                ir.properties.primitives.get(
                    _registry_name(selection.value.ref, "properties/primitives") or ""
                ),
                BooleanProperty,
            ):
                raise ValueError("exists requires a boolean property")
            _validate_predicates(ir, query, target.schema, selection.where)
        else:
            _validate_order(
                ir,
                target.schema,
                selection.order,
                stable=target.many,
                subject=f"related selection {alias!r}",
            )
            _validate_selection(ir, query, target.schema, selection.select)


def _validate_query(ir: DryvIR, query: Query) -> None:
    root = query.root.ref.removeprefix("#/schemas/")
    if not is_query_entity(ir, root):
        raise ValueError("query root must be a stored schema")
    for name, parameter in query.parameters.items():
        target = _reference_kind(parameter.value.ref)
        if not name.isidentifier() or target is None or not _property_exists(ir, *target):
            raise ValueError(f"query parameter {name!r} must name a registered property")
        if parameter.absent is not None:
            validate_absent(ir, query, root, name, parameter)

    if not query.include_deleted:
        for relation in query_relations(query):
            if (entered := entered_schema(ir, relation)) and soft_delete_marker(ir, entered):
                raise ValueError(
                    f"a relation reaches {entered!r}, whose deleted records it cannot yet skip; "
                    "set include_deleted to read them"
                )
    _validate_predicates(ir, query, root, query.where)
    for rule in query.rules:
        validate_query_expression(ir, root, rule, None)
    _validate_selection(ir, query, root, query.select)
    _validate_order(
        ir,
        root,
        query.order,
        stable=query.page is not None,  # keyset paging checks its own, stricter order
        subject="the paged query",
    )
    if query.keyset is not None:
        validate_keyset(ir, query, root)
    if query.full_text is not None:
        validate_full_text(ir, query, root, query.full_text)

    if query.cardinality == "zero-or-one":
        matches: set[str] = set()
        for predicate in query.where:
            if (
                not isinstance(predicate, QueryComparison)
                or predicate.operator != "equal"
                or (
                    predicate.parameter is not None
                    and query.parameters[predicate.parameter].optional
                )
            ):
                continue
            if not predicate.column.path:
                matches.add(predicate.column.field.field)
                continue
            if len(predicate.column.path) != 1:
                continue
            step = predicate.column.path[0]
            joined_schema = resolve_query_path(ir, root, [step]).schema
            if step.direction == "forward" and frozenset(
                {predicate.column.field.field}
            ) in unique_sets(ir, joined_schema):
                matches.add(step.field.field)
        if not any(
            key <= matches for key in unique_sets(ir, root, query.where, query.include_deleted)
        ):
            raise ValueError("zero-or-one queries require equality on a declared unique key")
    if query.page is not None:
        if query.cardinality != "many" or query.page.limit == query.page.offset:
            raise ValueError(
                "paging requires many results and distinct limit and offset parameters"
            )
        for name in (query.page.limit, query.page.offset):
            page_parameter = query.parameters.get(name)
            number = None if page_parameter is None else primitive(ir, page_parameter.value.ref)
            if not isinstance(number, NumberProperty) or number.kind != "integer":
                raise ValueError(f"paging parameter {name!r} must be an integer")


def _query_result_schema(ir: DryvIR, pointer: str, query_ref: str) -> bool:
    name = _registry_name(pointer, "schemas")
    schema = None if name is None else ir.schemas.get(name)
    return (
        schema is not None
        and schema.from_query is not None
        and schema.from_query.query.ref == query_ref
        and not schema.from_query.selection_path
    )


def _validate_operation_query(ir: DryvIR, name: str, operation: Operation) -> None:
    binding = operation.query
    assert binding is not None
    query = ir.queries.get(binding.query.ref.removeprefix("#/queries/"))
    if query is None:
        raise ValueError("query reference does not resolve")
    if isinstance(query, TransactionQuery):
        validate_transaction_operation(ir, name, operation, query)
        return
    if operation.role not in {None, "detail", "list", "search"}:
        raise ValueError("a named read can only implement a read operation")
    if binding.parameters.keys() != query.parameters.keys():
        raise ValueError("operation must bind every query parameter exactly once")
    policies = set(operation.access.required())
    query_root = query.root.ref.removeprefix("#/schemas/")
    for clause in [
        *(item.column for item in leaf_conditions(query.where)),
        *(item.column for item in query.order),
    ]:
        _validate_column_policy(ir, query_root, clause, policies)
    if query.keyset is not None:
        for key in effective_primary_key(ir, query_root) or ():
            column = QueryColumn(field=SchemaFieldRef(ref=query.root.ref, field=key))
            _validate_column_policy(ir, query_root, column, policies)
    _validate_query_policies(ir, query_root, query.select, policies)
    if query.full_text is not None:
        for column in search_columns(query.full_text):
            _validate_column_policy(ir, query_root, column, policies)
        members = list((binding.envelope or {}).values())
        if members.count("facets") != int(bool(query.full_text.facets)):
            raise ValueError("declare one facets output exactly when the search names facets")
        if members.count("next") != 1:
            raise ValueError("a full-text search exposes one keyset continuation field")
    for key, source in binding.parameters.items():
        parameter = query.parameters[key]
        if isinstance(source, QueryInputBinding):
            port = source.port
            if (
                port.ref != f"#/operations/{name}"
                or port.direction != "input"
                or port.field is None
            ):
                raise ValueError(f"parameter {key!r} requires a named input on this operation")
            input_field = operation_input_field(ir, operation, port.field)
            if input_field is None:
                raise ValueError(f"parameter {key!r} names an unknown input field")
            if (input_field.optional and not parameter.optional) or (
                input_field.field is not None
                and (input_field.field.array is not None or input_field.field.nullable)
            ):
                raise ValueError(f"parameter {key!r} has incompatible input usage")
            value = input_field.value
        else:
            policy = ir.policies.get(source.source.policy.ref.removeprefix("#/policies/"))
            if (
                source.source.policy.ref not in guaranteed_policies(ir, operation)
                or policy is None
                or policy.context is None
            ):
                raise ValueError(f"parameter {key!r} requires an attached policy")
            value = (policy.context.provides or {}).get(source.source.name)
        if value is None or value.ref != parameter.value.ref:
            raise ValueError(f"parameter {key!r} has incompatible input type")

    root = query.root.ref.removeprefix("#/schemas/")
    if operation.scope is not None and any(
        item.root_ref() != query.root.ref for item in operation.scope.bindings
    ):
        raise ValueError("operation scope must constrain the query root")
    store = effective_storage_store(ir, root)
    for app in ir.applications.values():
        if (
            store is not None
            and any(port.ref == f"#/operations/{name}" for port in app.provides)
            and not any(
                access.read and access.store.ref == f"#/stores/{store}" for access in app.stores
            )
        ):
            raise ValueError(f"provider application requires read access to store {store!r}")

    many = query.cardinality == "many"
    declared_failures = {failure.ref for failure in operation.failures}
    if not many and (binding.missing is None or binding.missing.ref not in declared_failures):
        raise ValueError("zero-or-one query requires a declared missing-result failure")
    http = operation.facets.http
    if (
        binding.missing is not None
        and http is not None
        and all(item.failure != binding.missing for item in http.failures)
    ):
        raise ValueError("the missing-result failure requires an HTTP failure mapping")
    if many and binding.missing is not None:
        raise ValueError("many-result queries cannot declare a missing-result failure")
    output = operation.output
    if output is None:
        raise ValueError("a query operation requires an output")
    if binding.envelope is None:
        query_name = binding.query.ref.removeprefix("#/queries/")
        if not _query_result_schema(ir, output.value.ref, binding.query.ref):
            raise ValueError(
                f"operation {name!r} returns {output.value.ref!r}, but a query-bound output must be the "
                f"schema derived from query {query_name!r}; a projection or any other schema cannot be a query result"
            )
        if (output.array is not None) != many:
            raise ValueError(
                f"operation {name!r} must return {'an array' if many else 'one object'} "
                f"to match the {query.cardinality} cardinality of query {query_name!r}"
            )
        return
    schema_name = _registry_name(output.value.ref, "schemas")
    if schema_name is None or output.array is not None:
        raise ValueError("query envelope must be a scalar output schema")
    fields = dict(effective_fields(ir, schema_name))
    if fields.keys() != binding.envelope.keys() or "rows" not in binding.envelope.values():
        raise ValueError("query envelope must bind each output field and include rows")
    for alias, member in binding.envelope.items():
        field = fields[alias]
        if member == "facets":
            if query.full_text is None:
                raise ValueError("facet counts require a full-text read")
            validate_facet_output(ir, query, query.full_text, field)
            continue
        if member == "next":
            text = None if field.ref is None else primitive(ir, field.ref)
            if (
                query.keyset is None
                or field.array
                or not (field.optional or field.nullable)
                or not isinstance(text, StringProperty)
            ):
                raise ValueError(
                    f"envelope field {alias!r} is the next cursor of a keyset read: an optional string"
                )
            continue
        if field.ref is None or field.optional or field.nullable:
            raise ValueError(f"envelope field {alias!r} must be required and non-null")
        if member == "rows":
            if (field.array is not None) != many or not _query_result_schema(
                ir, field.ref, binding.query.ref
            ):
                raise ValueError(f"envelope field {alias!r} must match query rows")
        else:
            number = primitive(ir, field.ref)
            if (
                (query.page is None and query.keyset is None)
                or field.array
                or not isinstance(number, NumberProperty)
                or number.kind != "integer"
            ):
                raise ValueError(f"envelope field {alias!r} requires integer page metadata")


def _validate_column_policy(ir: DryvIR, root: str, column: QueryColumn, policies: set[str]) -> None:
    _, field = resolve_query_column(ir, root, column)
    policy = None if field.policy is None else field.policy.read
    if policy is not None and policy.ref not in policies:
        raise ValueError("operation must require the query field's read policy")


def _validate_query_policies(
    ir: DryvIR,
    root: str,
    selection: dict[str, QuerySelection],
    policies: set[str],
) -> None:
    for item in selection.values():
        if isinstance(item, QueryFieldSelection):
            _validate_column_policy(ir, root, item.column, policies)
        elif isinstance(item, QueryCountSelection | QueryAggregateSelection | QueryExistsSelection):
            target = resolve_query_path(ir, root, item.path)
            for predicate in leaf_conditions(item.where):
                _validate_column_policy(ir, target.schema, predicate.column, policies)
        elif isinstance(item, QueryRelatedSelection):
            target = resolve_query_path(ir, root, item.path)
            for ordering in item.order:
                _validate_column_policy(ir, target.schema, ordering.column, policies)
            _validate_query_policies(ir, target.schema, item.select, policies)


def validate_queries(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, query in ir.queries.items():
        path = _child("#/queries", name)
        diagnostics.extend(_validate_group_reference(ir, query.group, _child(path, "group")))
        if query.feature is not None:
            feature = ir.features.get(query.feature.ref.removeprefix("#/features/"))
            if feature is None or feature.group != query.group:
                diagnostics.append(
                    _error(
                        "ir.query.invalid_feature", "feature must belong to the query's group", path
                    )
                )
        try:
            if isinstance(query, TransactionQuery):
                validate_transaction(ir, query)
            else:
                _validate_query(ir, query)
        except ValueError as error:
            diagnostics.append(_error("ir.query.invalid", str(error), path))
    for name, schema in ir.schemas.items():
        if schema.from_query is None:
            continue
        path = _child("#/schemas", name, "from_query")
        try:
            _, select = query_result_selection(ir, schema.from_query)
            for alias, item in select.items():
                if (
                    isinstance(item, QueryRelatedSelection)
                    and len(query_result_children(ir, schema.from_query, alias)) != 1
                ):
                    raise ValueError(
                        f"nested selection {alias!r} requires exactly one derived schema"
                    )
        except ValueError as error:
            diagnostics.append(_error("ir.query.invalid_result", str(error), path))
    for name, operation in ir.operations.items():
        if operation.query is not None:
            try:
                _validate_operation_query(ir, name, operation)
            except ValueError as error:
                diagnostics.append(
                    _error(
                        "ir.query.invalid_binding",
                        str(error),
                        _child("#/operations", name, "query"),
                    )
                )
    return diagnostics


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
