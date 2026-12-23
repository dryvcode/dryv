"""Check declared implementation guarantees over the complete selected operation graph."""

from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import (
    PersistencePlan,
    TransactionStepPlan,
)
from dryv.engine.contracts.generation.packs.backends import BackendCapabilities
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import (
    TEXT_MATCH_OPERATORS,
    Query,
    QueryAggregateSelection,
    QueryComparison,
    QueryCountSelection,
    QueryExistsSelection,
    QueryExpressionSelection,
    QueryFieldSelection,
    QueryNullCheck,
    QueryRelatedSelection,
    QuerySelection,
    leaf_conditions,
)
from dryv.engine.contracts.semantic.definitions.transactions import (
    TransactionQuery,
    TransactionStep,
)
from dryv.engine.modules.semantic.transactions import transaction_isolation


def validate_backend_operation(
    ir: DryvIR, operation: str, capabilities: BackendCapabilities
) -> None:
    visited: set[str] = set()

    def require(condition: bool, subject: str, feature: str) -> None:
        if not condition:
            raise ValueError(
                f"{subject}: backend {capabilities.backend} does not support {feature}"
            )

    def selections(items: dict[str, QuerySelection], subject: str) -> None:
        for value in items.values():
            if isinstance(
                value, QueryAggregateSelection | QueryCountSelection | QueryExistsSelection
            ):
                if value.where:
                    require("filters" in capabilities.queries, subject, "aggregate filters")
                if any(
                    not isinstance(item, QueryComparison | QueryNullCheck) for item in value.where
                ):
                    require(
                        "conditions" in capabilities.queries, subject, "nested aggregate conditions"
                    )
                for leaf in leaf_conditions(value.where):
                    if leaf.column.path:
                        require(capabilities.related_filters, subject, "related aggregate filters")
                    if isinstance(leaf, QueryComparison) and leaf.operator in TEXT_MATCH_OPERATORS:
                        require(
                            "text-match" in capabilities.queries, subject, "aggregate text matching"
                        )
                    if isinstance(leaf, QueryComparison) and leaf.operator in ("in", "not-in"):
                        require(
                            "list-filters" in capabilities.queries,
                            subject,
                            "aggregate list filters",
                        )
            if isinstance(value, QueryExpressionSelection):
                require("expressions" in capabilities.queries, subject, "computed expressions")
            elif isinstance(value, QueryRelatedSelection):
                require(
                    "nested" in capabilities.queries and "relations" in capabilities.queries,
                    subject,
                    "nested relationships",
                )
                selections(value.select, subject)
            elif isinstance(value, QueryCountSelection):
                require("counts" in capabilities.queries, subject, "counts")
            elif isinstance(value, QueryAggregateSelection | QueryExistsSelection):
                require(
                    "aggregates" in capabilities.queries
                    or ("direct-aggregates" in capabilities.queries and len(value.path) == 1),
                    subject,
                    f"{value.function if isinstance(value, QueryAggregateSelection) else 'exists'} over {len(value.path)} relations",
                )
            elif isinstance(value, QueryFieldSelection):
                require("fields" in capabilities.queries, subject, "field selections")
                if value.column.path:
                    require("relations" in capabilities.queries, subject, "relationships")

    def steps(items: list[TransactionStep], subject: str) -> None:
        for step in items:
            if step.kind == "savepoint":
                require(capabilities.savepoints, subject, f"savepoint {step.name}")
            if step.operation is not None:
                walk(step.operation.ref)
            steps(step.steps, subject)
            steps(step.otherwise, subject)

    def walk(ref: str) -> None:
        if ref in visited:
            return
        visited.add(ref)
        op = ir.operations[ref.removeprefix("#/operations/")]
        from dryv.engine.modules.semantic.schemas import effective_fields

        root_schema = op.mutation.target.ref if op.mutation is not None else None
        if op.query is not None:
            definition = ir.queries[op.query.query.ref.removeprefix("#/queries/")]
            if isinstance(definition, Query):
                root_schema = definition.root.ref
        if root_schema is not None and any(
            field.relation is not None and field.relation.enforcement == "foreign-key"
            for _, field in effective_fields(ir, root_schema.removeprefix("#/schemas/"))
        ):
            require(capabilities.foreign_keys, ref, "database-enforced foreign keys")

        if op.mutation is not None:
            from dryv.engine.modules.semantic.storage_hooks import hooks_for

            schema_name = op.mutation.target.ref.removeprefix("#/schemas/")
            for hook in hooks_for(ir, schema_name):
                require(hook.timing in capabilities.hook_timings, ref, f"hook timing {hook.timing}")
                require(
                    hook.coverage in capabilities.hook_coverage,
                    ref,
                    f"hook coverage {hook.coverage}",
                )
                if (
                    capabilities.backend == "mongodb"
                    and hook.coverage == "all-writes"
                    and hook.timing != "after-commit"
                ):
                    require(False, ref, "synchronous all-write storage hooks")
                walk(hook.operation.ref)
        if op.query is None:
            return
        query = ir.queries[op.query.query.ref.removeprefix("#/queries/")]
        if isinstance(query, TransactionQuery):
            require(capabilities.transactions, ref, "atomic transactions")
            isolation = transaction_isolation(ir, query)
            if isolation is not None:
                require(isolation in capabilities.isolation, ref, f"isolation {isolation}")
            steps(query.steps, ref)
        elif isinstance(query, Query):
            leaves = leaf_conditions(query.where)
            if any(item.column.path for item in leaves):
                require(capabilities.related_filters, ref, "related filters")
            if any(item.column.path for item in query.order):
                require(capabilities.related_order, ref, "related ordering")
            if query.rules:
                require("expressions" in capabilities.queries, ref, "boolean query expressions")
            if query.where:
                require("filters" in capabilities.queries, ref, "filters")
            if any(not isinstance(item, QueryComparison | QueryNullCheck) for item in query.where):
                require("conditions" in capabilities.queries, ref, "nested conditions")
            if any(
                isinstance(item, QueryComparison) and item.operator in TEXT_MATCH_OPERATORS
                for item in leaves
            ):
                require("text-match" in capabilities.queries, ref, "text matching")
            if any(
                isinstance(item, QueryComparison) and item.operator in ("in", "not-in")
                for item in leaves
            ):
                require("list-filters" in capabilities.queries, ref, "in and not-in filters")
            if query.pages is not None:
                require("page-numbers" in capabilities.queries, ref, "paging by page number")
            if query.dynamic is not None:
                require(
                    "dynamic" in capabilities.queries,
                    ref,
                    "caller-chosen sort, search and select",
                )
            if query.group_by:
                require("grouping" in capabilities.queries, ref, "grouped reads")
            if query.distinct:
                require("distinct" in capabilities.queries, ref, "distinct reads")
            selections(query.select, ref)

    walk(operation)


def validate_native_plan(plan: PersistencePlan) -> None:
    """Fail during planning for native requirements without a matching lowering."""
    if any(hook.definition.coverage == "managed-writes" for hook in plan.hooks):
        raise ValueError(
            f"{plan.operation}: managed-write native hooks require an explicit native hook binding"
        )
    if plan.custom is not None and plan.native is None:
        raise ValueError(f"{plan.operation}: native custom implementation binding is required")
    if set(plan.required_runtime_features) - {"retry", "idempotency"}:
        raise ValueError(
            f"{plan.operation}: native emitted/audited/external effects need an explicit adapter"
        )
    if plan.read is not None and (
        plan.read.page is not None or plan.read.pages is not None or plan.read.envelope is not None
    ):
        raise ValueError(f"{plan.operation}: native pagination/envelopes are not supported")
    if any(
        field.scalar in {"json", "schema", "geometry"}
        or field.patterns
        or field.multiple_of is not None
        for field in plan.input_fields
    ):
        raise ValueError(
            f"{plan.operation}: native composite/pattern/geometry inputs require a compatible implementation"
        )
    if plan.atomic is not None:

        def walk(items: list[TransactionStepPlan]) -> None:
            for step in items:
                if step.definition.kind == "savepoint":
                    raise ValueError(
                        f"{plan.operation}: native typed savepoint recovery requires a failure adapter"
                    )
                if step.operation is not None:
                    validate_native_plan(step.operation)
                walk(step.steps)
                walk(step.otherwise)

        walk(plan.atomic.steps)
