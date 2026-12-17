from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import (
    AssignmentPlan,
    CheckPlan,
    ColumnPlan,
    DatabaseFailurePlan,
    EmissionPlan,
    FailurePlan,
    FullTextPlan,
    KeysetPlan,
    OrderPlan,
    PagePlan,
    ParameterPlan,
    PersistencePlan,
    PredicatePlan,
    ReadPlan,
    RuntimeFeature,
    ScopePlan,
    SearchOrderPlan,
    SelectionPlan,
    SourcePlan,
    WritePlan,
)
from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.behavior.operations import (
    OperationScope,
    QueryInputBinding,
)
from dryv.engine.contracts.semantic.definitions.queries import (
    QueryAggregateSelection,
    QueryAllOf,
    QueryAnyOf,
    QueryColumn,
    QueryCountSelection,
    QueryExistsSelection,
    QueryExpressionSelection,
    QueryFieldSelection,
    QueryNot,
    QueryPredicate,
    QuerySelection,
)
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.modules.semantic.cache import invalidated_reads
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.query_paths import resolve_query_path
from dryv.engine.modules.semantic.schemas import (
    effective_fields,
    effective_storage_store,
    soft_delete_marker,
)

from .assignments import source_plan, system_fills
from .guarantees import order_plans, unique_failures
from .paths import path_plan
from .rules import rule_plan
from .schemas import field_plan, schema_plan


def column_plan(ir: DryvIR, root: str, column: QueryColumn) -> ColumnPlan:
    return ColumnPlan(path=path_plan(ir, root, column.path), field=column.field.field)


def _predicate(ir: DryvIR, root: str, item: QueryPredicate) -> PredicatePlan:
    if isinstance(item, QueryAllOf | QueryAnyOf):
        return PredicatePlan(operator=item.kind, items=predicates(ir, root, item.items))
    if isinstance(item, QueryNot):
        return PredicatePlan(operator="not", items=[_predicate(ir, root, item.item)])
    return PredicatePlan(
        column=column_plan(ir, root, item.column),
        operator="null" if item.kind == "null" else item.operator,
        parameter=None if item.kind == "null" else item.parameter,
        constant=None
        if item.kind == "null" or item.constant is None
        else CanonicalValue.model_validate(item.constant),
        is_null=item.is_null if item.kind == "null" else True,
    )


def predicates(ir: DryvIR, root: str, where: list[QueryPredicate]) -> list[PredicatePlan]:
    return [_predicate(ir, root, item) for item in where]


def selections(ir: DryvIR, root: str, select: dict[str, QuerySelection]) -> list[SelectionPlan]:
    result: list[SelectionPlan] = []
    for name, item in select.items():
        if isinstance(item, QueryExpressionSelection):
            result.append(
                SelectionPlan(name=name, kind="expression", rule=rule_plan(ir, item.rule))
            )
        elif isinstance(item, QueryFieldSelection):
            result.append(
                SelectionPlan(name=name, kind="field", column=column_plan(ir, root, item.column))
            )
        elif isinstance(item, QueryAggregateSelection | QueryExistsSelection | QueryCountSelection):
            target = resolve_query_path(ir, root, item.path).schema
            result.append(
                SelectionPlan(
                    name=name,
                    kind=item.kind,
                    function=item.function if isinstance(item, QueryAggregateSelection) else None,
                    target_field=item.field.field
                    if isinstance(item, QueryAggregateSelection)
                    else None,
                    path=path_plan(ir, root, item.path),
                    where=predicates(ir, target, item.where),
                )
            )
        else:
            target = resolve_query_path(ir, root, item.path).schema
            result.append(
                SelectionPlan(
                    name=name,
                    kind="related",
                    path=path_plan(ir, root, item.path),
                    select=selections(ir, target, item.select),
                    order=[
                        OrderPlan(
                            column=column_plan(ir, target, order.column), direction=order.direction
                        )
                        for order in item.order
                    ],
                )
            )
    return result


def failure_plan(ir: DryvIR, op: Operation, ref: str) -> FailurePlan:
    item = ir.failures[ref.removeprefix("#/failures/")]
    status = next(
        (
            mapping.status
            for mapping in ([] if op.facets.http is None else op.facets.http.failures)
            if mapping.failure.ref == ref
        ),
        500,
    )
    return FailurePlan(
        ref=ref, code=item.code, message=item.description or item.code, status=status
    )


def scope_plans(ir: DryvIR, root_ref: str | None, scope: OperationScope | None) -> list[ScopePlan]:
    return [
        ScopePlan(
            any_of=item.any_of is True,
            through=[]
            if root_ref is None
            else path_plan(ir, root_ref.removeprefix("#/schemas/"), item.through or []),
            field=item.target.field,
            policy=item.source.policy.ref,
            name=item.source.name,
        )
        for item in ([] if scope is None else scope.bindings)
    ]


def schema_closure(ir: DryvIR, refs: set[str]) -> set[str]:
    """The schemas and every schema their fields hold."""

    required = set(refs)
    pending = list(required)
    while pending:
        ref = pending.pop()
        for _, field in effective_fields(ir, ref.removeprefix("#/schemas/")):
            if field.kind == "schema" and field.ref and field.ref not in required:
                required.add(field.ref)
                pending.append(field.ref)
    return required


def emission_plans(ir: DryvIR, op: Operation) -> list[EmissionPlan]:
    bindings = {item.event.ref: item.payload for item in op.emissions}
    events = [(item.ref, ir.events[item.ref.removeprefix("#/events/")]) for item in op.emits]
    return [
        EmissionPlan(
            event=ref,
            delivery=event.delivery,
            has_payload=event.payload is not None,
            payload=bindings.get(ref),
        )
        for ref, event in events
    ]


def persistence_plan(
    ir: DryvIR, name: str, op: Operation, active: frozenset[str] = frozenset()
) -> PersistencePlan:
    if name in active:
        raise ValueError("recursive transaction operation")
    active = active | {name}
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery

    if op.query is not None:
        definition = ir.queries[op.query.query.ref.removeprefix("#/queries/")]
        if isinstance(definition, TransactionQuery):
            from .transactions import transaction_plan

            return transaction_plan(ir, name, op, definition, active)

    def failure(ref: str) -> FailurePlan:
        return failure_plan(ir, op, ref)

    read: ReadPlan | None = None
    write: WritePlan | None = None
    if op.query is not None:
        query = ir.queries[op.query.query.ref.removeprefix("#/queries/")]
        assert not isinstance(query, TransactionQuery)
        root = query.root.ref.removeprefix("#/schemas/")
        params: list[ParameterPlan] = []
        for key, param in query.parameters.items():
            source = op.query.parameters[key]
            value = (
                SourcePlan(kind="input", name=source.port.field or "")
                if isinstance(source, QueryInputBinding)
                else SourcePlan(
                    kind="policy", policy=source.source.policy.ref, name=source.source.name
                )
            )
            params.append(
                ParameterPlan(
                    name=key,
                    source=value,
                    optional=param.optional and param.absent != "require",
                    match_empty=param.absent == "empty",
                )
            )
        search = query.full_text
        read = ReadPlan(
            full_text=None
            if search is None
            else FullTextPlan(
                parameter=search.parameter,
                fields=[field.field for field in search.fields],
                facets={key: field.field for key, field in search.facets.items()},
                sort=search.sort,
                orders={
                    key: SearchOrderPlan(kind="relevance", direction="desc")
                    if choice == "relevance"
                    else SearchOrderPlan(
                        kind="field", field=choice.column.field.field, direction=choice.direction
                    )
                    for key, choice in search.orders.items()
                },
            ),
            rules=[rule_plan(ir, rule) for rule in query.rules],
            root=query.root.ref,
            parameters=params,
            where=predicates(ir, root, query.where)
            + (
                []
                if query.include_deleted or (marker := soft_delete_marker(ir, root)) is None
                else [
                    PredicatePlan(
                        column=ColumnPlan(path=[], field=marker), operator="null", is_null=True
                    )
                ]
            ),
            select=selections(ir, root, query.select),
            order=order_plans(ir, root, query),
            many=query.cardinality == "many",
            group_by=[column_plan(ir, root, column) for column in query.group_by or []],
            distinct=query.distinct,
            page=None
            if query.page is None
            else PagePlan(
                limit=query.page.limit,
                offset=query.page.offset,
                max_limit=query.page.max_limit,
                default_limit=query.page.default_limit,
            ),
            keyset=None
            if query.keyset is None
            else KeysetPlan(
                limit=query.keyset.limit,
                after=query.keyset.after,
                max_limit=query.keyset.max_limit,
                default_limit=query.keyset.default_limit,
            ),
            envelope=None if op.query.envelope is None else dict(op.query.envelope),
            missing=None if op.query.missing is None else failure(op.query.missing.ref),
        )
    if op.mutation is not None:
        mutation = op.mutation
        returning: list[SelectionPlan] | None = None
        if mutation.returning:
            schema = ir.schemas[mutation.returning.ref.removeprefix("#/schemas/")]
            assert schema.projection is not None
            returning = [
                SelectionPlan(
                    name=alias, kind="field", column=ColumnPlan(field=mapping.source_field)
                )
                for alias, mapping in schema.projection.fields.items()
            ]
        write = WritePlan(
            live_marker=None
            if op.mutation.kind == "create"
            else soft_delete_marker(ir, op.mutation.target.ref.removeprefix("#/schemas/")),
            root=mutation.target.ref,
            kind=mutation.kind,
            select=[
                AssignmentPlan(field=item.field.field, source=source_plan(item.value))
                for item in mutation.select
            ],
            set=[
                AssignmentPlan(field=item.field.field, source=source_plan(item.value))
                for item in mutation.set
            ]
            + system_fills(ir, mutation),
            returning=returning,
            envelope=mutation.envelope,
            missing=None if mutation.missing is None else failure(mutation.missing.ref),
        )
    required: set[str] = set()
    if read:
        required.add(read.root)

        def paths(items: list[SelectionPlan]) -> None:
            for item in items:
                for step in item.path + ([] if item.column is None else item.column.path):
                    required.update((step.source, step.target))
                for predicate in (leaf for entry in item.where for leaf in entry.leaves()):
                    if predicate.column is not None:
                        for step in predicate.column.path:
                            required.update((step.source, step.target))
                for ordering in item.order:
                    for step in ordering.column.path:
                        required.update((step.source, step.target))
                paths(item.select)

        paths(read.select)
        required_columns: list[PredicatePlan | OrderPlan] = [
            *(leaf for entry in read.where for leaf in entry.leaves()),
            *read.order,
        ]
        for item in required_columns:
            if item.column is not None:
                for step in item.column.path:
                    required.update((step.source, step.target))
    if write:
        required.add(write.root)
    input_ref = None if op.input is None or op.input.schema_ is None else op.input.schema_.ref
    if input_ref:
        required.add(input_ref)
    else:
        for input_field in operation_input_fields(ir, op):
            if input_field.value is not None and input_field.value.ref.startswith("#/schemas/"):
                required.add(input_field.value.ref)
    root_ref = read.root if read is not None else write.root if write is not None else None
    scope = scope_plans(ir, root_ref, op.scope)
    for bound in scope:
        for step in bound.through:
            required.update((step.source, step.target))
    required = schema_closure(ir, required)
    from dryv.engine.contracts.semantic import SchemaField

    input_fields = [
        field_plan(
            ir,
            item.name,
            item.field
            if item.field is not None
            else SchemaField(
                kind="schema"
                if item.value and item.value.ref.startswith("#/schemas/")
                else "property",
                ref=None if item.value is None else item.value.ref,
                optional=True if item.optional else None,
                sensitive=True if item.sensitive else None,
            ),
        )
        for item in operation_input_fields(ir, op)
    ]
    runtime_requirements: tuple[tuple[RuntimeFeature, bool], ...] = (
        ("async", op.execution.mode == "async"),
        ("retry", op.execution.retry is not None),
        ("idempotency", op.execution.idempotency is not None),
        ("audit", op.execution.audit is not None and op.execution.audit.required),
        ("events", bool(op.emits)),
    )
    root_schema = read.root if read is not None else write.root if write is not None else None
    store = (
        None
        if root_schema is None
        else effective_storage_store(ir, root_schema.removeprefix("#/schemas/"))
    )
    custom = None
    if op.effects is not None and op.query is None and op.mutation is None:
        from dryv.engine.contracts.generation.context.persistence import CustomOperationPlan
        from dryv.engine.contracts.generation.value_schema import ValueSchema
        from dryv.engine.modules.generation.execution.values import ValueSchemas

        if op.effects.external or op.effects.transaction != "participant":
            raise ValueError(
                "custom persistence requires a transaction participant without external effects"
            )
        stores = {
            item.ref.removeprefix("#/stores/") for item in [*op.effects.reads, *op.effects.writes]
        }
        if len(stores) != 1 or not stores <= ir.stores.keys():
            raise ValueError("custom persistence requires one declared canonical store")
        store = next(iter(stores))
        value_schemas = ValueSchemas(ir)
        output_schema = (
            ValueSchema(type="null")
            if op.output is None
            else value_schemas.reference(op.output.value.ref)
        )
        if op.output is not None and op.output.array is not None:
            output_schema = ValueSchema(
                type="array",
                items=output_schema,
                min_items=op.output.array.min,
                max_items=op.output.array.max,
            )
        custom = CustomOperationPlan(
            reads=[item.ref for item in op.effects.reads],
            writes=[item.ref for item in op.effects.writes],
            output_schema=value_schemas.close(output_schema),
        )
    hooks = []
    if op.mutation is not None:
        from dryv.engine.contracts.generation.context.persistence import StorageHookPlan
        from dryv.engine.modules.semantic.storage_hooks import hooks_for, validate_storage_hooks

        schema_name = op.mutation.target.ref.removeprefix("#/schemas/")
        validate_storage_hooks(ir, schema_name)
        for hook in hooks_for(ir, schema_name):
            hook_name = hook.operation.ref.removeprefix("#/operations/")
            if (
                hook.timing != "after-commit"
                and hook.coverage == "managed-writes"
                and not op.access.covers(ir.operations[hook_name].access)
            ):
                raise ValueError(
                    "operation must require policies needed by synchronous managed hooks"
                )
            hooks.append(
                StorageHookPlan(
                    definition=hook,
                    operation=persistence_plan(ir, hook_name, ir.operations[hook_name], active),
                )
            )
    features: set[RuntimeFeature] = {
        feature for feature, required in runtime_requirements if required
    }
    for hook_plan in hooks:
        if hook_plan.definition.timing != "after-commit":
            features.update(
                feature
                for feature in hook_plan.operation.required_runtime_features
                if feature in ("events", "audit")
            )
    return PersistencePlan(
        idempotency=op.execution.idempotency,
        emissions=emission_plans(ir, op),
        retry_attempts=1 if op.execution.retry is None else op.execution.retry.max_attempts,
        retry_backoff=0
        if op.execution.retry is None or op.execution.retry.backoff is None
        else op.execution.retry.backoff.seconds,
        timeout_seconds=None if op.execution.timeout is None else op.execution.timeout.seconds,
        store=store,
        custom=custom,
        hooks=hooks,
        required_runtime_features=sorted(features),
        transaction=custom is not None
        or (op.execution.transaction is not None and op.execution.transaction.required),
        cache_seconds=None if op.execution.cache is None else op.execution.cache.ttl.seconds,
        cache_shared=bool(op.execution.cache and op.execution.cache.shared),
        invalidates=invalidated_reads(ir, op),
        operation=f"#/operations/{name}",
        schemas=[schema_plan(ir, ref.removeprefix("#/schemas/")) for ref in sorted(required)],
        input=input_ref,
        input_fields=input_fields,
        read=read,
        write=write,
        authenticated=op.access.authenticated,
        policies=[[item.ref for item in group] for group in op.access.requirements()],
        scope=scope,
        checks=[
            CheckPlan(rule=rule_plan(ir, item.rule), failure=failure(item.failure.ref))
            for item in op.checks
        ],
        failures=[
            DatabaseFailurePlan(
                kind=item.kind,
                failure=failure(item.failure.ref),
                field=None if item.field is None else item.field.field,
                constraint=item.constraint,
            )
            for item in op.database_failures
        ]
        + unique_failures(ir, op, failure),
    )
