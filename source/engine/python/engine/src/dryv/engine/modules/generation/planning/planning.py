from __future__ import annotations

from pathlib import PurePosixPath

from dryv.engine.contracts.engine import Diagnostic, EngineProject
from dryv.engine.contracts.generation.packs import (
    DryvPack,
)
from dryv.engine.contracts.generation.usage import DryvUsage, IRSource, LocalPackSource
from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.generation.packs import PackDiscoveryError, discover_pack_files
from dryv.engine.modules.semantic.base_resolution import resolve_bases
from dryv.engine.modules.semantic.loading import (
    LoaderError,
    load_project_entrypoint,
    load_workspace_document,
)

from .graph.collisions import validate_artifact_collisions
from .graph.dependencies import resolve_generated_dependencies
from .graph.exports import plan_export_templates
from .graph.files import expand_planned_files
from .graph.invocations import plan_producer_invocations
from .graph.representations import build_representation_index
from .models import (
    BoundProvider,
    ExportEdge,
    GeneratedDependency,
    GenerationPlan,
    InvocationOwnershipEdge,
    PlannedFileArtifact,
    PlannedPack,
    PlannedRepresentation,
    PlanningError,
    RepresentationIndex,
    TemplateInvocationPlan,
    diagnostic_from_error,
)
from .resolution.bindings import binding_order, validate_bindings
from .resolution.inputs import (
    _resolve_destination_root,
    _resolve_destination_roots,
    _resolved_pack_inputs,
)
from .resolution.operation_bindings import validate_operation_bindings
from .resolution.security import delegated_rules, unhandled_security_rules
from .selection import build_semantic_indexes
from .selection.applications import activation_indexes, application_closure
from .selection.index import SemanticIndexes
from .selection.matching import matched_subjects

_PACK_MANIFEST = "dryv.pack.yaml"


def _manifest_path(pack_root: str) -> str:
    return f"{pack_root.rstrip('/')}/{_PACK_MANIFEST}"


def _ordered_diagnostics(values: list[Diagnostic]) -> tuple[Diagnostic, ...]:
    severity_order = {"info": 0, "warning": 1, "error": 2}

    def key(item: Diagnostic) -> tuple[int, str, str, str, str, int, int]:
        location = item.location
        return (
            severity_order[item.severity],
            item.code,
            item.source,
            item.message,
            location.path if location is not None else "",
            location.line if location is not None and location.line is not None else 0,
            location.column if location is not None and location.column is not None else 0,
        )

    unique = {key(item): item for item in values}
    return tuple(unique[item] for item in sorted(unique))


def plan_project(project: EngineProject) -> GenerationPlan:
    """Compile canonical Runtime IR and Task 01 packs into a deterministic Task 02 plan."""

    diagnostics: list[Diagnostic] = []
    planned_packs: list[PlannedPack] = []
    invocations: list[TemplateInvocationPlan] = []
    artifacts: list[PlannedFileArtifact] = []
    ownership_edges: list[InvocationOwnershipEdge] = []
    generated_dependencies: list[GeneratedDependency] = []
    export_edges: list[ExportEdge] = []
    representation_entries: list[PlannedRepresentation] = []

    try:
        entrypoint = load_project_entrypoint(project)
        if not isinstance(entrypoint, DryvUsage):
            raise PlanningError(
                "usage.wrong_document",
                f"engine entrypoint {project.entrypoint!r} must be a dryv.usage document",
                source="usage",
            )
        # Each referenced authoring source is loaded and indexed exactly once per plan.
        source_indexes: dict[str, SemanticIndexes] = {}
        try:
            referenced_sources = entrypoint.referenced_authoring_sources()
        except ValueError as exc:
            raise PlanningError("usage.selection.invalid", str(exc), source="usage") from exc
        for source_name, usage_source in referenced_sources.items():
            if not isinstance(usage_source, IRSource):
                raise PlanningError(
                    "usage.author_not_materialized",
                    (
                        f"authoring source {source_name!r} must be compiled to "
                        "canonical Runtime IR before planning"
                    ),
                    source="authoring",
                )
            ir_document = load_workspace_document(project.workspace, usage_source.path)
            if not isinstance(ir_document, DryvIR):
                raise PlanningError(
                    "runtime.ir.wrong_document",
                    f"usage source {usage_source.path!r} must resolve to Canonical Runtime IR",
                    source="runtime",
                )
            source_indexes[source_name] = build_semantic_indexes(resolve_bases(ir_document))

        try:
            active_packs = entrypoint.active_pack_names()
        except ValueError as exc:
            raise PlanningError("usage.selection.invalid", str(exc), source="usage") from exc
        if entrypoint.build.selection.with_dependencies and entrypoint.build.selection.apps:
            for alias in entrypoint.build.selection.apps:
                app_activation = entrypoint.applications[alias]
                source_ir = source_indexes[app_activation.authoring.name].ir
                dependencies = application_closure(
                    source_ir, {app_activation.application.ref.removeprefix("#/applications/")}
                )
                for candidate in entrypoint.applications.values():
                    if (
                        candidate.authoring.name == app_activation.authoring.name
                        and candidate.application.ref.removeprefix("#/applications/")
                        in dependencies
                    ):
                        active_packs.update(
                            pack.name
                            for pack in candidate.packs
                            if entrypoint.packs[pack.name].enabled
                            and (
                                not entrypoint.build.selection.packs
                                or pack.name in entrypoint.build.selection.packs
                            )
                        )
        entrypoint = entrypoint.model_copy(
            update={
                "packs": {
                    name: pack for name, pack in entrypoint.packs.items() if name in active_packs
                }
            }
        )
        manifests: dict[str, DryvPack] = {}
        for pack_activation, activation in sorted(entrypoint.packs.items()):
            if not activation.enabled:
                continue
            source_name = activation.source.ref.removeprefix("#/sources/packs/")
            pack_source = entrypoint.sources.packs.get(source_name)
            if not isinstance(pack_source, LocalPackSource):
                raise PlanningError(
                    "pack.source.not_materialized",
                    (
                        f"pack {pack_activation!r} must be materialized into the virtual "
                        "workspace before Engine planning"
                    ),
                    source="pack",
                )
            pack_root = str(PurePosixPath(pack_source.path) / activation.source.path)
            manifest_path = _manifest_path(pack_root)
            loaded = load_workspace_document(project.workspace, manifest_path)
            if not isinstance(loaded, DryvPack):
                raise PlanningError(
                    "pack.wrong_document",
                    f"{manifest_path!r} must contain a dryv.pack document",
                    source="pack",
                )
            manifests[pack_activation] = loaded
        validate_bindings(entrypoint, manifests)
        provided: dict[str, dict[str, BoundProvider]] = {}

        for pack_activation in binding_order(entrypoint, manifests):
            activation = entrypoint.packs[pack_activation]
            document = manifests[pack_activation]
            source_name = activation.source.ref.removeprefix("#/sources/packs/")
            pack_source = entrypoint.sources.packs[source_name]
            assert isinstance(pack_source, LocalPackSource)
            pack_root = str(PurePosixPath(pack_source.path) / activation.source.path)
            base_indexes = source_indexes[entrypoint.pack_authoring_source_name(activation)]
            app = entrypoint.application_for_pack(pack_activation)
            indexes = activation_indexes(
                base_indexes,
                None if app is None else app.application.ref.removeprefix("#/applications/"),
                pack_activation,
                activation,
                entrypoint.build.selection.stores,
                relay_capable="relay" in document.capabilities.security,
            )

            validate_operation_bindings(entrypoint, activation, document, indexes)
            diagnostics.extend(
                unhandled_security_rules(
                    pack_activation, document, indexes, delegated_rules(activation, manifests)
                )
            )

            if (
                "operation.usecase" in document.provides
                and not document.capabilities.transaction_queries
            ):
                for indexed_operation in indexes.selection.for_subject("operation"):
                    operation = indexed_operation.item
                    if (
                        isinstance(operation, Operation)
                        and operation.query is not None
                        and isinstance(
                            indexes.ir.queries.get(
                                operation.query.query.ref.removeprefix("#/queries/")
                            ),
                            TransactionQuery,
                        )
                    ):
                        raise PlanningError(
                            "pack.transaction_queries.unsupported",
                            f"pack {document.key} must declare transaction_queries support",
                        )

            if (
                document.capabilities.backend is not None
                and "operation.usecase" in document.provides
            ):
                from dryv.engine.modules.generation.persistence.capabilities import (
                    validate_backend_operation,
                )

                for selected_operation in indexes.selection.for_subject("operation"):
                    try:
                        validate_backend_operation(
                            indexes.ir,
                            selected_operation.identity.ref,
                            document.capabilities.backend,
                        )
                    except ValueError as error:
                        raise PlanningError(
                            "pack.backend.unsupported", f"pack {document.key}: {error}"
                        ) from error

            if "schema.persistence" in document.provides:
                from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
                    effective_storage_indexes,
                )

                if any(
                    index.nulls_not_distinct
                    for name in indexes.ir.schemas
                    for index in effective_storage_indexes(indexes.ir, name)
                ) and not (
                    document.capabilities.backend is not None
                    and document.capabilities.backend.index_nulls_not_distinct
                ):
                    raise PlanningError(
                        "pack.index_nulls_not_distinct.unsupported",
                        f"pack {document.key} must explicitly support null-equality unique indexes",
                    )

            persistence = (
                document.capabilities.persistence or "schema.persistence" in document.provides
            )
            if persistence and base_indexes.ir.stores:
                if activation.store is None:
                    raise PlanningError(
                        "pack.store.required",
                        f"persistence pack {pack_activation} must select one store",
                    )
                if not document.capabilities.stores:
                    raise PlanningError(
                        "pack.store.unsupported",
                        f"pack {document.key} does not declare store support",
                    )
                selected_store = activation.store.ref.removeprefix("#/stores/")
                from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
                    store_partitioning,
                )

                if store_partitioning(base_indexes.ir, selected_store):
                    if not document.capabilities.partitioning:
                        raise PlanningError(
                            "pack.partitioning.unsupported",
                            f"pack {document.key} must declare partitioning support for store {selected_store}",
                        )
                    from dryv.engine.modules.generation.migrations.snapshot import storage_snapshot

                    try:
                        storage_snapshot(base_indexes.ir, selected_store)
                    except ValueError as exc:
                        raise PlanningError("store.partitioning.invalid", str(exc)) from exc
                if app is not None:
                    semantic_app = base_indexes.ir.applications[
                        app.application.ref.removeprefix("#/applications/")
                    ]
                    if not any(
                        access.store.ref == activation.store.ref and access.read
                        for access in semantic_app.stores
                    ):
                        raise PlanningError(
                            "application.store.inaccessible",
                            f"application {app.application.ref} cannot access {activation.store.ref}",
                        )
                if not document.capabilities.references and any(
                    field.relation is not None and field.relation.enforcement == "reference"
                    for subject in indexes.selection.subjects
                    if subject.identity.subject == "schema"
                    for field in base_indexes.ir.schemas[
                        subject.identity.ref.removeprefix("#/schemas/")
                    ].fields.values()
                ):
                    raise PlanningError(
                        "pack.reference.unsupported",
                        f"pack {document.key} does not declare application-reference support",
                    )

            supplied = dict(activation.inputs)
            for name, declaration in document.inputs.items():
                if declaration.selected is None:
                    continue
                if name in supplied:
                    raise PlanningError(
                        "pack.inputs.read_only",
                        f"input {name!r} is computed from a selection",
                        source="usage",
                    )
                selection = document.selections[declaration.selected]
                supplied[name] = bool(
                    matched_subjects(selection, indexes.selection.for_subject(selection.subject))
                )
            resolved_inputs = _resolved_pack_inputs(document.inputs, supplied)
            enabled = frozenset(item.name for item in resolved_inputs if item.value is True)
            destination_root = _resolve_destination_root(entrypoint, activation)
            destinations = _resolve_destination_roots(
                entrypoint, pack_activation, activation, document
            )
            source_root = (
                pack_root
                if document.source == "."
                else str(PurePosixPath(pack_root) / document.source)
            )
            planned_packs.append(
                PlannedPack(
                    activation=pack_activation,
                    key=document.key,
                    pack_root=pack_root,
                    source_root=source_root,
                    destination_root=destination_root,
                    destination_name=activation.destination.ref.removeprefix("#/destinations/"),
                    inputs=resolved_inputs,
                )
            )
            try:
                discovery = discover_pack_files(
                    project.workspace,
                    pack_root=pack_root,
                    pack=document,
                )
            except PackDiscoveryError as exc:
                raise PlanningError(exc.code, str(exc), source="pack") from exc
            unknown_outputs = sorted(set(activation.outputs) - set(document.templates))
            if unknown_outputs:
                raise PlanningError(
                    "usage.pack.outputs.unknown",
                    (f"pack {pack_activation!r} overrides unknown template {unknown_outputs[0]!r}"),
                    source="usage",
                )

            producer_invocations = plan_producer_invocations(
                enabled=enabled,
                pack_activation=pack_activation,
                pack=document,
                discovery=discovery,
                indexes=indexes,
                diagnostics=diagnostics,
                output_overrides=activation.outputs,
            )
            producer_artifacts, producer_ownership = expand_planned_files(
                pack_activation=pack_activation,
                pack_key=document.key,
                discovery=discovery,
                invocations=producer_invocations,
                destinations=destinations,
                indexes=indexes,
                include_global_resources=True,
            )

            (
                pack_invocations,
                pack_artifacts,
                pack_ownership,
                pack_export_edges,
            ) = plan_export_templates(
                enabled=enabled,
                pack_activation=pack_activation,
                pack=document,
                discovery=discovery,
                indexes=indexes,
                destinations=destinations,
                producer_invocations=producer_invocations,
                producer_artifacts=producer_artifacts,
                producer_ownership=producer_ownership,
                diagnostics=diagnostics,
            )

            pack_representations = build_representation_index(
                pack_invocations,
                pack_artifacts,
            )
            pack_artifacts, pack_dependencies = resolve_generated_dependencies(
                invocations=pack_invocations,
                artifacts=pack_artifacts,
                representations=pack_representations,
                indexes=indexes,
                bound={
                    slot: provided[reference.name][slot]
                    for slot, reference in activation.bind.items()
                },
                provided=frozenset(document.provides),
            )
            pack_artifacts_by_identity = {item.identity: item for item in pack_artifacts}
            provided[pack_activation] = {
                slot: BoundProvider(
                    pack=pack_activation,
                    templates=tuple(provision.template.key for provision in provisions),
                    representations=pack_representations,
                    artifacts=pack_artifacts_by_identity,
                )
                for slot, provisions in document.provides.items()
            }

            invocations.extend(pack_invocations)
            artifacts.extend(pack_artifacts)
            ownership_edges.extend(pack_ownership)
            export_edges.extend(pack_export_edges)
            generated_dependencies.extend(pack_dependencies)
            representation_entries.extend(pack_representations.entries)

        ordered_artifacts = tuple(sorted(artifacts, key=lambda item: item.sort_key))
        validate_artifact_collisions(ordered_artifacts)

        return GenerationPlan(
            packs=tuple(sorted(planned_packs, key=lambda item: item.activation)),
            invocations=tuple(
                sorted(
                    invocations,
                    key=lambda item: (
                        item.pack,
                        item.template_key,
                        item.identity.partition,
                    ),
                )
            ),
            artifacts=ordered_artifacts,
            ownership_edges=tuple(
                sorted(
                    ownership_edges,
                    key=lambda item: (
                        item.invocation.stable_id,
                        item.artifact.stable_id,
                    ),
                )
            ),
            generated_dependencies=tuple(
                sorted(
                    generated_dependencies,
                    key=lambda item: (
                        item.consumer.stable_id,
                        item.sort_key,
                    ),
                )
            ),
            export_edges=tuple(
                sorted(
                    export_edges,
                    key=lambda item: (
                        item.barrel.stable_id,
                        item.sort_key,
                    ),
                )
            ),
            representations=RepresentationIndex(
                tuple(
                    sorted(
                        representation_entries,
                        key=lambda item: (
                            item.key.pack,
                            item.key.template,
                            item.key.subject.sort_key,
                        ),
                    )
                )
            ),
            diagnostics=_ordered_diagnostics(diagnostics),
        )
    except LoaderError as exc:
        diagnostics.append(
            Diagnostic(
                severity="error",
                code="planner.load_failed",
                message=str(exc),
                source="planner",
            )
        )
    except PlanningError as exc:
        diagnostics.append(diagnostic_from_error(exc))

    return GenerationPlan(diagnostics=_ordered_diagnostics(diagnostics))
