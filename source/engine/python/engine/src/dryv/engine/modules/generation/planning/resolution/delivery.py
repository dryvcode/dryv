"""Resolve delivery before rendering. No generated file establishes verified behavior."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, TypeAlias

from dryv.engine.contracts.generation.delivery import ContractFact, DeliveryPlan, Responsibility
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.packs.slots import SlotName
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.generation.fingerprints import contract_facts, digest_value
from dryv.engine.modules.generation.planning.models import PlannedFileArtifact, PlanningError
from dryv.engine.modules.generation.planning.selection import SemanticIndexes
from dryv.engine.modules.semantic.transactions import transaction_participants

from .security import SECURITY_RULES, SERVER_RULES, Declarations

Role: TypeAlias = Literal[
    "transport",
    "service",
    "repository",
    "provider",
    "policy",
    "worker",
    "verification",
    "client",
    "interface",
]
Mode: TypeAlias = Literal[
    "generated", "provider", "query", "rank", "service", "delegated", "interface"
]
Scope: TypeAlias = tuple[str, str]


def deliveries(
    usage: DryvUsage,
    manifests: Mapping[str, DryvPack],
    sources: Mapping[str, SemanticIndexes],
    owners: Mapping[tuple[str, str, str], str],
    files: tuple[PlannedFileArtifact, ...],
) -> tuple[DeliveryPlan, ...]:
    targets: dict[Scope, dict[str, str]] = {}
    for (source, app, key), owner in owners.items():
        targets.setdefault((source, app), {})[key] = owner
    strict: dict[Scope, str] = {}
    workers: dict[Scope, dict[str, str]] = {}
    for alias, activation in sorted(usage.applications.items()):
        if activation.workers and not activation.production:
            raise PlanningError(
                "delivery.worker.invalid", f"{alias}: enable production to bind workers"
            )
        if not activation.production or (
            usage.build.selection.apps and alias not in usage.build.selection.apps
        ):
            continue
        if (usage.build.selection.packs or usage.build.selection.stores) and not any(
            pack.name in manifests for pack in activation.packs
        ):
            continue
        scope = (activation.authoring.name, activation.application.ref)
        if scope in strict:
            raise PlanningError(
                "delivery.ambiguous", f"{alias}: duplicate production application {scope[1]}"
            )
        if (
            activation.verifier is None
            or activation.verifier not in activation.packs
            or activation.verifier.name not in manifests
            or manifests[activation.verifier.name].info.purpose != "testing"
        ):
            raise PlanningError(
                "delivery.verifier.missing",
                f"{alias}: select a verification pack in this application",
            )
        strict[scope] = activation.verifier.name
        workers[scope] = {}
        for worker in activation.workers:
            worker_ref = worker.operation.ref
            if worker_ref in workers[scope]:
                raise PlanningError(
                    "delivery.worker.duplicate", f"{alias}: duplicate worker for {worker_ref}"
                )
            workers[scope][worker_ref] = worker.service.name
        targets.setdefault(scope, {})
    represented: dict[tuple[str, str], list[PlannedFileArtifact]] = {}
    for artifact in files:
        if artifact.ownership == "managed":
            for subject in artifact.represented_subjects:
                if subject.subject == "operation":
                    represented.setdefault((artifact.pack, subject.ref), []).append(artifact)

    def exports(pack: str, slot: SlotName, subject: str) -> bool:
        if pack not in manifests:
            return False
        templates = {
            item.template.root.removeprefix("#/templates/")
            for item in manifests[pack].provides.get(slot, [])
        }
        return (
            len(
                [
                    item
                    for item in represented.get((pack, subject), [])
                    if item.template_key in templates and item.symbols
                ]
            )
            == 1
        )

    result = []
    for (source, app), selected in sorted(targets.items()):
        if source not in sources:
            raise PlanningError(
                "delivery.source.missing", f"select the authoring source {source} for {app}"
            )
        ir = sources[source].ir
        verifier = strict.get((source, app))
        required = set(selected)
        if verifier:
            application = ir.applications.get(app.removeprefix("#/applications/"))
            if application is None:
                raise PlanningError("delivery.application.missing", app)
            if not application.provides:
                raise PlanningError(
                    "delivery.intent.missing",
                    f"{app}: explicitly declare provided operations for production delivery",
                )
            if application.relays:
                raise PlanningError(
                    "delivery.relay.unsupported",
                    f"{app}: a relay requires verified authority at both endpoints",
                )
            if application.execution and application.execution.workflows:
                raise PlanningError(
                    "delivery.worker.missing", f"{app}: select a verified workflow worker"
                )
            for provided in application.provides:
                operation = ir.operations[provided.ref.removeprefix("#/operations/")]
                facets = [
                    key
                    for key in type(operation.facets).model_fields
                    if getattr(operation.facets, key)
                ]
                required.update(f"{key.upper()}:{provided.ref}" for key in facets or ["service"])
        missing = sorted(required - selected.keys())
        if missing:
            raise PlanningError(
                "delivery.owner.missing",
                f"{app}: select an enabled production executor for {', '.join(missing)}",
            )
        direct = workers.get((source, app), {})
        for worker_ref in direct:
            if f"HTTP:{worker_ref}" not in selected:
                raise PlanningError(
                    "delivery.worker.invalid",
                    f"{worker_ref}: require an active HTTP service to share",
                )
        declared = Declarations(
            ir=ir,
            policies={f"#/policies/{key}": v for key, v in ir.policies.items()},
            schemas={f"#/schemas/{key}": schema for key, schema in ir.schemas.items()},
            queries={f"#/queries/{key}": q for key, q in ir.queries.items()},
        )
        rows: list[Responsibility] = []
        for key, owner in sorted(selected.items()):
            facet, ref = key.split(":", 1)
            op = ir.operations[ref.removeprefix("#/operations/")]
            selected_pack = usage.packs[owner]
            binding = next(
                (item for item in selected_pack.implementations if item.operation.ref == ref), None
            )
            mode: Mode = binding.role if binding and binding.role else "generated"
            rules: list[str] = sorted(
                rule
                for rule, test in {**SECURITY_RULES, **SERVER_RULES}.items()
                if test(op, declared)
            )
            obligations = [
                "compatibility",
                "behavior",
                *rules,
                *[f"failure:{f.ref}" for f in op.failures],
            ]
            facts = contract_facts(ir, ref, client=False)
            if op.input:
                obligations.append("input")
            if op.output:
                obligations.append("output")
            if op.query or op.mutation:
                obligations.append("persistence")
                obligations.append(
                    "mutation"
                    if op.mutation
                    else "transaction"
                    if isinstance(
                        ir.queries.get(op.query.query.ref.removeprefix("#/queries/"))
                        if op.query
                        else None,
                        TransactionQuery,
                    )
                    else "read"
                )
            if op.mutation:
                obligations.extend(["cardinality", "concurrency"])
            if op.emits:
                obligations.append("delivery")
            if mode == "rank":
                obligations.extend(["score-cardinality", "stable-ranking", "projection"])
            if op.scope:
                obligations.append("visibility")
            if op.execution.idempotency:
                obligations.append("replay")
            if op.execution.audit:
                obligations.append("audit")
            calls = transaction_participants(ir, op)
            if calls:
                obligations.extend(["rollback", "transfer", *calls])

            def add(
                role: Role,
                pack: str,
                execution: Mode,
                depends: list[str],
                inputs: list[ContractFact],
                *,
                source: str = source,
                app: str = app,
                key: str = key,
                ref: str = ref,
                verifier: str | None = verifier,
                obligations: list[str] = obligations,
                rows: list[Responsibility] = rows,
                facet: str = facet,
                rules: list[str] = rules,
            ) -> str:
                identity = f"{source}:{app}:{key}:{role}"
                if role == "client":
                    identity += f":{pack}"
                outputs = represented.get((pack, ref), [])
                symbols = sorted({sym.value for item in outputs for sym in item.symbols})
                if verifier and not outputs:
                    raise PlanningError(
                        "delivery.output.missing",
                        f"{identity}: {pack} must generate a managed binding for {ref}",
                    )
                # A supplied row adapter owns the row contract. Policy and
                # transactional acceptance remain mandatory on the composed service.
                checks = (
                    ["compatibility", "behavior", "read-bound"]
                    if role == "repository" and execution == "query" and "read-bound" in rules
                    else obligations
                )
                signature = digest_value(
                    [
                        identity,
                        pack,
                        execution,
                        sorted(depends),
                        symbols,
                        manifests[pack].capabilities.model_dump(mode="json", exclude_none=True),
                        checks,
                        [item.digest for item in inputs],
                    ]
                )
                rows.append(
                    Responsibility(
                        id=identity,
                        operation=ref,
                        facet=facet,
                        role=role,
                        owner=pack,
                        mode=execution,
                        dependencies=sorted(depends),
                        guarantees=rules,
                        symbols=symbols,
                        obligations=sorted(set(checks)),
                        facts=inputs,
                        contract=signature,
                    )
                )
                return identity

            dependencies = []
            if op.access.policy_refs():
                dependencies.append(add("policy", owner, "generated", [], facts))
            if mode == "provider":
                dependencies.append(add("provider", owner, mode, calls, facts))
            service = owner
            if facet == "RPC":
                delegate = selected_pack.bind.get("operation.implementation")
                if delegate:
                    service = delegate.name
                    if not exports(
                        service, "operation.implementation", ref
                    ) or usage.application_for_pack(service) != usage.application_for_pack(owner):
                        raise PlanningError(
                            "delivery.delegate.invalid",
                            f"{owner}: bind a unique implementation of {ref} in {app}",
                        )
                    mode = "delegated"
                elif verifier:
                    raise PlanningError(
                        "delivery.delegate.missing",
                        f"{owner}: bind operation.implementation for {ref}",
                    )
                else:
                    mode = "interface"
            if op.query or op.mutation:
                dependencies.append(
                    add("repository", service, mode if mode == "query" else "generated", [], facts)
                )
            execution = add(
                "interface" if mode == "interface" else "service",
                service,
                mode,
                dependencies,
                facts,
            )
            transport = add("transport", owner, "generated", [execution], facts)
            consumers = []
            for name, manifest in sorted(manifests.items()):
                if (
                    manifest.info.purpose == "clients"
                    and (name, ref) in represented
                    and usage.application_for_pack(name) == usage.application_for_pack(owner)
                    and usage.pack_authoring_source_name(usage.packs[name]) == source
                ):
                    consumers.append(
                        add(
                            "client",
                            name,
                            "generated",
                            [transport],
                            contract_facts(ir, ref, client=True),
                        )
                    )
            if verifier:
                add("verification", verifier, "generated", [transport, *consumers], facts)
                if facet == "HTTP" and ref in direct:
                    worker_service = direct[ref]
                    link = (
                        usage.packs[worker_service].bind.get("operation.implementation")
                        if worker_service in manifests
                        else None
                    )
                    repository = link.name if link else ""
                    if (
                        len({owner, worker_service, repository}) != 3
                        or not exports(worker_service, "operation.usecase", ref)
                        or not exports(repository, "operation.implementation", ref)
                        or any(
                            usage.application_for_pack(pack) != usage.application_for_pack(owner)
                            for pack in (worker_service, repository)
                        )
                        or not op.query
                        or not isinstance(
                            ir.queries.get(op.query.query.ref.removeprefix("#/queries/")), Query
                        )
                        or mode != "generated"
                    ):
                        raise PlanningError(
                            "delivery.worker.invalid",
                            f"{ref}: bind a generated read through a unique local use case and repository in {app}",
                        )
                    direct_key = f"WORKER:{ref}"
                    required.add(direct_key)
                    repo_id = add(
                        "repository",
                        repository,
                        "delegated",
                        [execution],
                        facts,
                        key=direct_key,
                        facet="WORKER",
                    )
                    use_case = add(
                        "service",
                        worker_service,
                        "delegated",
                        [repo_id],
                        facts,
                        key=direct_key,
                        facet="WORKER",
                    )
                    worker_id = add(
                        "worker",
                        worker_service,
                        "delegated",
                        [use_case],
                        facts,
                        key=direct_key,
                        facet="WORKER",
                    )
                    add(
                        "verification",
                        verifier,
                        "generated",
                        [worker_id],
                        facts,
                        key=direct_key,
                        facet="WORKER",
                    )
        result.append(
            DeliveryPlan(
                source=source,
                application=app,
                required=sorted(required),
                excluded=sorted(
                    f"#/operations/{name}"
                    for name in ir.operations
                    if not any(key.endswith(f":#/operations/{name}") for key in required)
                    and not any(f"#/operations/{name}" in row.dependencies for row in rows)
                ),
                responsibilities=sorted(rows, key=lambda item: item.id),
            )
        )
    return tuple(result)
