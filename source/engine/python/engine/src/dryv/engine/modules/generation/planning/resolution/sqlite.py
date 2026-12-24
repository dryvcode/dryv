"""Reject unimplemented SQLite action semantics before rendering any service."""

from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.generation.planning.models import PlanningError
from dryv.engine.modules.semantic.schemas import soft_delete_marker


def check_sqlite_action(ir: DryvIR, ref: str, op: Operation, pack: str, store: str | None) -> None:
    def require(supported: bool, requirement: str) -> None:
        if not supported:
            raise PlanningError(
                "operation.executor.unsupported", f"{pack} SQLite {ref}: unsupported {requirement}"
            )

    require(op.feature is not None, "operation without feature owner")
    require(op.input is None or op.input.schema_ is not None, "inline parameters")
    try:
        plan = persistence_plan(ir, ref.removeprefix("#/operations/"), op)
    except ValueError as error:
        raise PlanningError(
            "operation.executor.unsupported", f"{pack} SQLite {ref}: {error}"
        ) from error
    require(plan.store is not None and plan.store == store, "missing or mismatched store")
    require(not set(plan.required_runtime_features) - {"events"}, "runtime features")
    if plan.emissions:
        require(
            bool(plan.write and plan.write.batch_input and not plan.scope)
            and all(
                item.delivery == "at-most-once"
                and not item.has_payload
                and not item.payload
                and not ir.events[item.event.removeprefix("#/events/")].listeners
                and not ir.events[item.event.removeprefix("#/events/")].live
                for item in plan.emissions
            ),
            "only payload-free at-most-once notifications after an atomic batch",
        )
    if plan.authenticated or plan.policies or plan.scope:
        require(
            plan.authenticated
            and bool(plan.scope)
            and len({s.field for s in plan.scope}) == len(plan.scope)
            and all(not b.any_of and not b.through for b in plan.scope)
            and all([b.policy] in plan.policies for b in plan.scope)
            and (plan.read is not None or (plan.write is not None and plan.write.kind != "create")),
            "caller or scope binding",
        )
        for slot in plan.scope:
            context = ir.policies[slot.policy.removeprefix("#/policies/")].context
            value = context.provides.get(slot.name) if context and context.provides else None
            require(
                bool(value and value.ref.startswith("#/properties/primitives/")),
                "non-primitive scope",
            )

    require(not (plan.checks or any(s.checks for s in plan.schemas)), "checks")
    require(
        not (plan.hooks or plan.failures or plan.atomic or op.effects),
        "effects, conflict mapping or transaction steps",
    )
    require(
        not (
            plan.cache_seconds
            or plan.invalidates
            or plan.idempotency
            or op.execution.retry
            or op.execution.timeout
            or op.execution.job
            or op.execution.approval
            or op.execution.stream
            or op.execution.transaction
            or op.execution.mode != "sync"
        ),
        "execution controls",
    )
    require(
        not any(field.scalar == "decimal" for schema in plan.schemas for field in schema.fields),
        "lossy decimal",
    )
    read, write = plan.read, plan.write
    if read:
        if read.keyset:
            require(
                bool(
                    read.many
                    and read.order
                    and read.envelope
                    and sorted(read.envelope.values()) == ["next", "rows"]
                    and op.output
                    and op.output.array is None
                    and 0 < read.keyset.max_limit < 4294967295
                ),
                "keyset without ordered rows and continuation",
            )
        require(
            (
                read.keyset is not None
                or (
                    read.many
                    and read.most is not None
                    and read.most <= 4294967295
                    and bool(op.output and op.output.array is not None)
                )
            )
            or (
                not read.many
                and read.missing is not None
                and bool(op.output and op.output.array is None)
            ),
            "read without a bounded result list",
        )
        require(
            not (
                read.full_text
                or read.page
                or read.pages
                or read.rules
                or read.dynamic
                or read.distinct
                or read.group_by
                or (read.envelope and not read.keyset)
                or op.paging
            ),
            "advanced read",
        )
        if read.missing and read.missing.ref:
            require(
                ir.failures[read.missing.ref.removeprefix("#/failures/")].payload is None,
                "missing failure payload",
            )

        temporal = {
            f.name
            for schema in plan.schemas
            if schema.id == read.root
            for f in schema.fields
            if f.scalar == "instant" and f.precision is None
        }
        require(
            not any(o.column.field in temporal for o in read.order)
            and not any(
                p.column and p.column.field in temporal and p.operator != "null" for p in read.where
            ),
            "ordering or comparing instants without fixed UTC precision",
        )
        for selection in read.select:
            if selection.kind == "field":
                require(
                    selection.column is not None and not selection.column.path, "nonlocal column"
                )
                continue
            require(
                not read.keyset
                and selection.kind in {"count", "exists", "related"}
                and len(selection.path) == 1
                and selection.path[0].many
                and not selection.where
                and not selection.path[0].matches
                and not soft_delete_marker(ir, selection.path[0].target.removeprefix("#/schemas/")),
                "relation or aggregate",
            )
            if selection.kind == "related":
                require(
                    all(
                        column.kind == "field"
                        and column.column is not None
                        and not column.column.path
                        for column in selection.select
                    )
                    and all(not term.column.path for term in selection.order)
                    and bool(selection.order),
                    "unordered or nested relation",
                )
        require(all(not item.column.path for item in read.order), "relation order")
        require(
            all(
                p.source.kind == "input"
                and not p.array
                and (
                    not p.optional
                    or (
                        read.keyset is not None and p.name in {read.keyset.limit, read.keyset.after}
                    )
                )
                for p in read.parameters
            ),
            "query parameter",
        )
        require(
            all(
                p.column is not None
                and not p.column.path
                and ((p.operator == "equal" and p.parameter is not None) or p.operator == "null")
                for p in read.where
            ),
            "filter",
        )
    elif write:
        require(
            not any(s.field == a.field for s in plan.scope for a in write.set),
            "change of record scope",
        )
        require(
            write.kind in {"create", "update", "delete", "soft-delete"}
            and (write.kind != "update" or bool(write.set))
            and not write.returning,
            "write shape",
        )
        require(all(item.source.kind == "input" for item in write.select), "selector")
        if write.kind == "soft-delete":
            require(
                bool(write.live_marker)
                and all(
                    item.source.kind == "now" and item.field == write.live_marker
                    for item in write.set
                )
                and any(
                    field.name == write.live_marker
                    and field.scalar == "instant"
                    and field.precision == "millisecond"
                    for schema in plan.schemas
                    if schema.id == write.root
                    for field in schema.fields
                ),
                "soft deletion requires a millisecond UTC marker",
            )
        else:
            require(
                all(item.source.kind in {"input", "increment"} for item in write.set), "assignment"
            )
        require(
            write.kind != "create" or all(item.source.kind == "input" for item in write.set),
            "create assignment",
        )
        if write.missing and write.missing.ref:
            require(
                ir.failures[write.missing.ref.removeprefix("#/failures/")].payload is None,
                "missing failure payload",
            )
    else:
        require(False, "missing read or write")
