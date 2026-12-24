"""Check selected execution contracts before planning any output files."""

from __future__ import annotations

from collections.abc import Mapping

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.packs.document import SecurityRule
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.contracts.semantic import Operation
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryComparison,
    QueryFieldSelection,
)
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.generation.planning.models import PlanningError
from dryv.engine.modules.generation.planning.selection import SemanticIndexes
from dryv.engine.modules.semantic.transactions import transaction_participants

from .http_responses import check_http_responses
from .naming import name_variants
from .security import delegated_rules, selected_operations, unhandled_security_rules


def _adapter_projection(query: Query) -> bool:
    """An extension cannot enforce criteria that its projection does not expose."""
    if (
        query.cardinality != "many"
        or not query.most
        or query.full_text
        or query.order
        or query.group_by
        or query.distinct
        or query.dynamic
    ):
        return False
    projected = [
        item.column.field.field
        for item in query.select.values()
        if isinstance(item, QueryFieldSelection) and not item.column.path
    ]
    return len(projected) == len(query.select) and all(
        isinstance(test, QueryComparison)
        and test.operator == "equal"
        and not test.column.path
        and test.column.field.field in projected
        and (
            test.parameter is None
            or (
                test.parameter in query.parameters and not query.parameters[test.parameter].optional
            )
        )
        for test in query.where
    )


def check_coverage(
    usage: DryvUsage,
    name: str,
    manifests: Mapping[str, DryvPack],
    indexes: SemanticIndexes,
    owners: dict[tuple[str, str, str], str],
) -> list[Diagnostic]:
    activation = usage.packs[name]
    document = manifests[name]
    guarantees = document.capabilities
    check_http_responses(usage, name, manifests, indexes)
    gate = guarantees.execution
    enabled = True
    if gate is not None:
        control = gate.ref.removeprefix("#/inputs/")
        enabled = activation.inputs.get(control, document.inputs[control].default) is True
    bindings = {item.operation.ref: item.role for item in activation.implementations}
    providers = {item.ref for item in activation.policy_providers}
    if len(providers) != len(activation.policy_providers):
        raise PlanningError("operation.provider.duplicate", f"{name}: duplicate policy provider")
    if providers and (not guarantees.extensions or "policies" not in guarantees.security):
        raise PlanningError(
            "operation.provider.unsupported", f"{name}: cannot execute policy providers"
        )
    if not enabled and (activation.production or providers or any(bindings.values())):
        assert gate is not None
        raise PlanningError(
            "operation.execution.disabled", f"{name}: enable {gate.ref} for execution"
        )

    def claim(ref: str, facet: str) -> None:
        app = usage.application_for_pack(name)
        key = (
            usage.pack_authoring_source_name(activation),
            app.application.ref if app else "",
            f"{facet}:{ref}",
        )
        previous = owners.setdefault(key, name)
        if previous != name:
            raise PlanningError(
                "operation.execution.duplicate",
                f"{name} ({document.key}) {ref} {facet} is already executed by {previous}",
            )

    if enabled and guarantees.extensions:
        required: set[str] = set()
        for item in selected_operations(document, indexes):
            op = item.item
            ref = item.identity.ref
            if not isinstance(op, Operation):
                continue
            role = bindings.get(ref)
            if not activation.production and not providers and ref not in bindings:
                continue
            label = f"{name} ({document.key}) {ref}"
            if op.facets.http is None or ref in indexes.relay_operations:
                if role:
                    raise PlanningError(
                        "operation.implementation.unsupported",
                        f"{label}: select a local HTTP operation",
                    )
                continue
            for policy in op.access.policy_refs():
                declaration = indexes.ir.policies[policy.ref.removeprefix("#/policies/")]
                if declaration.custom or (declaration.context and declaration.context.provides):
                    required.add(policy.ref)
                    if (providers or activation.production) and policy.ref not in providers:
                        raise PlanningError(
                            "operation.provider.missing",
                            f"{label}: bind {policy.ref} in policy_providers",
                        )
            if not activation.production and ref not in bindings:
                continue
            if activation.production:
                claim(ref, "HTTP")
            if ref in bindings and not role:
                raise PlanningError(
                    "operation.implementation.missing",
                    f"{label}: specify a supported implementation role",
                )
            query = (
                None
                if op.query is None
                else indexes.ir.queries[op.query.query.ref.removeprefix("#/queries/")]
            )
            persistent = query is not None or op.mutation is not None
            from dryv.engine.modules.semantic.operations import unknown_properties

            unknown = unknown_properties(indexes.ir, op.input) if op.input else None
            if unknown and (
                unknown != "reject"
                or (
                    op.input
                    and op.input.schema_
                    and op.facets.http.method == "GET"
                    and not guarantees.strict_schema_get
                )
            ):
                raise PlanningError(
                    "operation.input.unsupported",
                    f"{label}: use reject with named query fields or a JSON body",
                )
            if query and not isinstance(query, TransactionQuery) and query.rules:
                raise PlanningError(
                    "operation.execution.unsupported",
                    f"{label}: read eligibility expressions require an evaluator",
                )
            participants = transaction_participants(indexes.ir, op)
            if participants and role != "provider":
                raise PlanningError(
                    "operation.participant.missing",
                    f"{label}: bind a provider for {', '.join(participants)}",
                )
            for participant in participants:
                child = indexes.ir.operations[participant.removeprefix("#/operations/")]
                if (
                    not child.input
                    or not child.input.schema_
                    or not child.output
                    or child.output.array
                    or child.output.stream
                    or not child.output.value.ref.startswith("#/schemas/")
                    or child.execution.idempotency
                    or child.execution.retry
                    or child.execution.timeout
                    or child.execution.cache
                    or child.scope
                    or child.execution.job
                    or child.execution.approval
                ):
                    raise PlanningError(
                        "operation.participant.unsupported",
                        f"{label}: {participant} requires a synchronous schema-to-schema participant without separate execution controls",
                    )
            if role == "rank" and (
                not isinstance(query, Query)
                or query.cardinality != "many"
                or not query.order
                or not query.most
                or query.keyset
                or query.page
                or query.pages
                or query.dynamic
                or op.paging
                or op.execution.cache
                or not op.query
                or op.query.envelope
                or not op.output
                or not op.output.array
            ):
                raise PlanningError(
                    "operation.implementation.ranking",
                    f"{label}: ranking requires a bounded ordered generated list without cache, envelope or paging",
                )
            if role == "query" and (query is None or isinstance(query, TransactionQuery)):
                raise PlanningError(
                    "operation.implementation.unsupported",
                    f"{label}: a query extension requires an ordinary read",
                )
            if (
                role == "query"
                and query is not None
                and not isinstance(query, TransactionQuery)
                and (query.keyset or query.page or query.pages)
            ):
                raise PlanningError(
                    "operation.implementation.paging",
                    f"{label}: a result adapter cannot enforce query paging or continuations; "
                    "use the generated reader",
                )
            if (
                role == "query"
                and isinstance(query, Query)
                and (not _adapter_projection(query) or (op.query and op.query.envelope))
            ):
                raise PlanningError(
                    "operation.implementation.projection",
                    f"{label}: result adapters need a bounded flat selection with projected equality filters. Use the generated reader for ordered, dynamic or grouped results",
                )
            if role == "provider" and (not persistent or op.execution.cache):
                raise PlanningError(
                    "operation.implementation.unsupported",
                    f"{label}: a provider requires an uncached generated read or write",
                )
            if role == "service" and persistent:
                raise PlanningError(
                    "operation.implementation.unsupported",
                    f"{label}: a service cannot discard an authored read or write",
                )
            if not role and not persistent:
                raise PlanningError(
                    "operation.execution.missing",
                    f"{label} HTTP: declare a read, write or typed service implementation",
                )
            if role and (not op.input or not op.input.schema_):
                mode = "empty" if not op.input else "fields"
                if mode not in guarantees.extension_inputs:
                    raise PlanningError(
                        "operation.implementation.unsupported",
                        f"{label}: {role} does not support {mode} input",
                    )
            if role in {"query", "service"} and (op.execution.cache or op.scope or op.paging):
                raise PlanningError(
                    "operation.implementation.unsupported",
                    f"{label}: use generated execution to enforce scope, caching and paging",
                )
            if (role or activation.production) and (
                (op.output and op.output.stream)
                or (op.input and any(port.stream for port in op.input.fields or []))
                or op.execution.job
                or op.execution.approval
                or op.execution.retry
                or op.execution.timeout
                or (op.effects and (op.effects.external or op.effects.transaction == "forbidden"))
            ):
                raise PlanningError(
                    "operation.execution.unsupported",
                    f"{label}: unsupported stream, job, approval, retry, timeout or transaction effects",
                )
        if unused := sorted(providers - required):
            raise PlanningError(
                "operation.provider.unused",
                f"{name}: no selected local HTTP operation requires {unused[0]}",
            )
    executor = None
    if guarantees.rpc_executor:
        grant_names: dict[str, str] = {}
        for target in selected_operations(document, indexes):
            operation = target.item
            if not isinstance(operation, Operation):
                continue
            for policy in operation.access.policy_refs():
                symbol = name_variants(policy.ref.removeprefix("#/policies/")).pascal
                previous = grant_names.setdefault(symbol, policy.ref)
                if previous != policy.ref:
                    raise PlanningError(
                        "operation.policy.collision",
                        f"{name} {target.identity.ref}: {previous} and {policy.ref} share grant {symbol}",
                    )
        crate = activation.inputs.get(guarantees.rpc_executor.ref.removeprefix("#/inputs/"))
        if crate:
            binding = activation.bind.get("operation.implementation")
            if not binding or binding.name not in manifests:
                raise PlanningError(
                    "operation.executor.missing",
                    f"{name}: bind operation.implementation for RPC execution",
                )
            executor = manifests[binding.name]
            implementation = usage.packs[binding.name]
            execution_gate = executor.capabilities.execution
            backend = executor.capabilities.backend
            if (
                not execution_gate
                or not backend
                or backend.backend != "sqlite"
                or not implementation.enabled
                or (activation.production and not implementation.production)
                or usage.pack_authoring_source_name(activation)
                != usage.pack_authoring_source_name(implementation)
                or not executor.package
                or implementation.inputs.get(execution_gate.ref.removeprefix("#/inputs/"))
                is not True
                or implementation.inputs.get(executor.package.name.ref.removeprefix("#/inputs/"))
                != crate
                or usage.application_for_pack(name) != usage.application_for_pack(binding.name)
                or "operation.implementation" not in executor.provides
            ):
                raise PlanningError(
                    "operation.executor.invalid",
                    f"{name}: {binding.name} must export enabled SQLite operations for {crate}",
                )
    # A production dispatcher only delegates the guarantees of its bound execution contract.
    delegated: frozenset[SecurityRule] = (
        frozenset(executor.capabilities.security)
        if executor
        else delegated_rules(activation, manifests)
        if not activation.production
        else frozenset()
    )
    if (
        enabled
        and gate
        and guarantees.backend
        and guarantees.backend.backend == "sqlite"
        and "operation.implementation" in document.provides
    ):
        from .sqlite import check_sqlite_action

        # Storage receives verified values only from a matching dispatcher. Its direct
        # repository API is privileged, like the underlying connection.
        for caller, manifest in manifests.items():
            server = usage.packs[caller]
            contract = manifest.capabilities.rpc_executor
            binding = server.bind.get("operation.implementation")
            if (
                contract
                and server.enabled
                and binding
                and binding.name == name
                and (server.production or not activation.production)
                and server.inputs.get(contract.ref.removeprefix("#/inputs/"))
                and server.select == activation.select
                and server.exclude == activation.exclude
                and usage.application_for_pack(caller) == usage.application_for_pack(name)
                and usage.pack_authoring_source_name(server)
                == usage.pack_authoring_source_name(activation)
            ):
                delegated = frozenset(
                    rule
                    for rule in manifest.capabilities.security
                    if rule in {"authentication", "policies", "policy-groups"}
                )
                break

        for selected in selected_operations(document, indexes):
            if isinstance(selected.item, Operation):
                check_sqlite_action(
                    indexes.ir,
                    selected.identity.ref,
                    selected.item,
                    name,
                    activation.store.ref.removeprefix("#/stores/") if activation.store else None,
                )
    findings = list(unhandled_security_rules(name, document, indexes, delegated))
    if findings and activation.production:
        first = findings[0]
        raise PlanningError(first.code, first.message, source="pack")
    if activation.production and document.info.purpose == "backend" and not guarantees.extensions:
        # A dispatch-only server cannot assume a service implements a database plan
        # or controls invocation timing. Require an explicit RPC selection.
        operations = [s for s in document.selections.values() if s.subject == "operation"]
        if not operations or not all(
            s.filter and s.filter.all and s.filter.all.facet == "rpc" for s in operations
        ):
            raise PlanningError(
                "operation.execution.unsupported", f"{name}: no production execution contract"
            )
        for item in selected_operations(document, indexes):
            op = item.item
            if not isinstance(op, Operation):
                continue
            ref = item.identity.ref
            if (
                (executor is None and (op.query or op.mutation))
                or (executor is not None and not (op.query or op.mutation))
                or op.effects
                or op.execution.transaction
                or op.execution.retry
                or op.execution.timeout
                or op.execution.stream
                or op.execution.cache
                or op.execution.invalidates
                or op.execution.mode != "sync"
            ):
                raise PlanningError(
                    "operation.execution.unsupported",
                    f"{name} {ref}: RPC dispatch cannot implement this execution plan",
                )
            claim(ref, "RPC")
    return findings
