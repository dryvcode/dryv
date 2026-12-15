from __future__ import annotations

from pathlib import PurePosixPath

from dryv.engine.contracts.generation.usage.build import ImportAddressing
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import (
    ExportEdge,
    GeneratedDependency,
    PlannedFileArtifact,
    PlannedSymbol,
    ResolvedInputValue,
    SubjectIdentity,
)

from . import planning_file, planning_reference
from .links import SemanticLinkSource, project_semantic_link
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .naming import NameProjector
from .pack_connection import project_pack_connection
from .planning_values import (
    _SLOT_FIELDS,
    _address,
    _address_directory,
    _artifact,
    _contains_path,
    _distinct_producers,
    _named_symbol,
    _object,
    _relative_path,
)
from .requests import RequestedField, RequestedRoot, requested_children
from .session import ProjectionSession
from .session_error import ContextProjectionError
from .unit import project_unit


class PlanningContextProjector:
    def __init__(self, session: ProjectionSession, names: NameProjector) -> None:
        self.session = session
        self.names = names

    def project_file(self, request: RequestedRoot | RequestedField) -> ProjectedObject:
        return planning_file.project_file(self, request)

    def project_unit(self, request: RequestedRoot | RequestedField) -> ProjectedObject:
        return project_unit(self.session, request)

    def project_pack(self, request: RequestedRoot | RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("pack")):
            if child.name == "database":
                import hashlib
                import json

                from dryv.engine.contracts.generation.migrations.objects import DatabaseObjectsPlan
                from dryv.engine.modules.generation.migrations.objects import database_objects_plan

                activation = self.session.usage.packs[self.session.pack.activation]
                if activation.store is None:
                    raise ContextProjectionError(
                        "database.store.required", "database objects require a selected store"
                    )
                store_name = activation.store.ref.removeprefix("#/stores/")
                connection = self.session.usage.stores.get(store_name)
                if connection is None:
                    raise ContextProjectionError(
                        "database.connection.required",
                        "database objects require an explicit backend connection",
                    )
                object_plan = database_objects_plan(
                    self.session.ir, store_name, connection.driver, activation.implementations
                )
                document = object_plan.model_dump_json(by_alias=True)
                schema = json.dumps(DatabaseObjectsPlan.model_json_schema(by_alias=True))
                values = {
                    "document": document,
                    "digest": hashlib.sha256(document.encode()).hexdigest(),
                    "schema_document": schema,
                    "record_schema_document": schema,
                }
                database_fields = []
                for requested in requested_children(child, ContextTypeRef("database-objects")):
                    if requested.name == "implementations":
                        database_fields.append(
                            ProjectedField(
                                "implementations",
                                ProjectedCollection(
                                    tuple(
                                        _object(
                                            [
                                                ProjectedField(
                                                    field.name,
                                                    ProjectedScalar(getattr(binding, field.name)),
                                                )
                                                for field in requested_children(
                                                    requested,
                                                    ContextTypeRef("custom-implementation"),
                                                )
                                            ]
                                        )
                                        for binding in object_plan.implementations
                                    )
                                ),
                            )
                        )
                    else:
                        database_fields.append(
                            ProjectedField(requested.name, ProjectedScalar(values[requested.name]))
                        )
                fields.append(ProjectedField("database", _object(database_fields)))
                continue
            elif child.name == "execution":
                import json

                from dryv.engine.contracts.generation.execution import (
                    ExecutionDocument,
                    ExecutionPlan,
                )
                from dryv.engine.modules.generation.execution.planning import (
                    execution_plan,
                    plan_digest,
                )
                from dryv.engine.modules.generation.persistence.data_steps import uses_data_steps

                from .application_scope import active_application

                application, _ = active_application(self.session)
                try:
                    plan = execution_plan(self.session.ir, application)
                    if (
                        any(
                            operation.persistence is not None
                            and operation.persistence.atomic is not None
                            for operation in plan.operations.values()
                        )
                        and not self.session.pack_document.capabilities.transaction_queries
                    ):
                        raise ValueError("execution pack must declare transaction_queries support")
                    if (
                        any(
                            operation.persistence is not None
                            and uses_data_steps(operation.persistence)
                            for operation in plan.operations.values()
                        )
                        and not self.session.pack_document.capabilities.transaction_data_steps
                    ):
                        raise ValueError(
                            "execution pack must declare transaction_data_steps support"
                        )
                except ValueError as error:
                    raise ContextProjectionError("execution.invalid", str(error)) from error
                values = {
                    "document": plan.model_dump_json(by_alias=True),
                    "schema_document": json.dumps(
                        ExecutionPlan.model_json_schema(by_alias=True), sort_keys=True
                    ),
                    "record_schema_document": json.dumps(
                        ExecutionDocument.model_json_schema(by_alias=True), sort_keys=True
                    ),
                    "digest": plan_digest(plan),
                }
                fields.append(
                    ProjectedField(
                        "execution",
                        _object(
                            [
                                ProjectedField(
                                    requested.name, ProjectedScalar(values[requested.name])
                                )
                                for requested in requested_children(
                                    child, ContextTypeRef("execution")
                                )
                            ]
                        ),
                    )
                )
                continue
            if child.name == "connection":
                fields.append(
                    ProjectedField("connection", project_pack_connection(self.session, child))
                )
                continue
            if child.name == "store":
                activation = self.session.usage.packs[self.session.pack.activation]
                fields.append(
                    ProjectedField(
                        "store",
                        ProjectedNull()
                        if activation.store is None
                        else ProjectedScalar(activation.store.ref.removeprefix("#/stores/")),
                    )
                )
                continue
            if child.name != "inputs":
                raise ContextProjectionError(
                    "context.projection.unsupported",
                    f"PackContext field {child.name!r} is unsupported",
                )
            input_fields: list[ProjectedField] = []
            for requested in child.children:
                resolved = next(
                    (
                        item.value
                        for item in self.session.pack.inputs
                        if item.name == requested.name
                    ),
                    None,
                )
                declared = requested.name in self.session.pack_document.inputs
                if not declared:
                    raise ContextProjectionError(
                        "context.projection.pack_input_undeclared",
                        f"pack input {requested.name!r} is not declared",
                    )
                if resolved is None:
                    input_fields.append(ProjectedField(requested.name, ProjectedNull()))
                else:
                    input_fields.append(
                        ProjectedField(requested.name, self._pack_input_value(resolved))
                    )
            fields.append(ProjectedField("inputs", _object(input_fields)))
        return _object(fields)

    def _pack_input_value(self, value: ResolvedInputValue) -> ProjectedValue:
        if isinstance(value, (str, bool, int, float)):
            return ProjectedScalar(value)
        if isinstance(value, tuple):
            items: list[ProjectedValue] = []
            for item in value:
                if not isinstance(item, (str, bool, int, float)):
                    raise ContextProjectionError(
                        "context.projection.pack_input_invalid",
                        "resolved pack input contains a non-scalar collection item",
                    )
                items.append(ProjectedScalar(item))
            return ProjectedCollection(tuple(items))
        raise ContextProjectionError(
            "context.projection.pack_input_invalid",
            f"unsupported resolved pack input type {type(value).__name__}",
        )

    def _project_source(self, path: str, request: RequestedField) -> ProjectedObject:
        fields = [
            ProjectedField("path", ProjectedScalar(path))
            for child in requested_children(request, ContextTypeRef("file-source"))
            if child.name == "path"
        ]
        return _object(fields)

    def _addressing(
        self, pack_activation: str, destination_name: str
    ) -> tuple[ImportAddressing, PurePosixPath] | None:
        """The import alias for a pack's files: its activation's, else its destination's."""
        destination = self.session.usage.destinations.code[destination_name]
        activation = self.session.usage.packs.get(pack_activation)
        addressing = (activation.imports if activation is not None else None) or destination.imports
        if addressing is None:
            return None
        if addressing.path is not None:
            return addressing, PurePosixPath(addressing.path)
        assert addressing.root is not None
        return addressing, PurePosixPath(destination.path) / addressing.root

    def _project_file_path(
        self,
        source: PlannedFileArtifact,
        request: RequestedField,
    ) -> ProjectedObject:
        workspace = PurePosixPath(source.workspace_path)
        import_base: str | None = None
        if any(
            child.name == "import_base"
            for child in requested_children(request, ContextTypeRef("file-path"))
        ):
            planned_pack = next(
                (item for item in self.session.plan.packs if item.activation == source.pack), None
            )
            if planned_pack is not None:
                addressing = self._addressing(
                    source.pack, source.destination_name or planned_pack.destination_name
                )
                if addressing is not None:
                    destination_root = source.workspace_path[: -len(source.pack_path)].rstrip("/")
                    # A file outside the alias root (for example a unit's root tsconfig) has none.
                    if _contains_path(addressing[1], PurePosixPath(destination_root)):
                        import_base = _address_directory(*addressing, destination_root)
        values = {
            "pack": source.pack_path,
            "workspace": source.workspace_path,
            "directory": "" if str(workspace.parent) == "." else str(workspace.parent),
            "name": workspace.name,
            "import_base": import_base,
        }
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("file-path")):
            value = values[child.name]
            projected: ProjectedValue = ProjectedNull() if value is None else ProjectedScalar(value)
            fields.append(ProjectedField(child.name, projected))
        return _object(fields)

    def _project_symbols(
        self,
        symbols: tuple[PlannedSymbol, ...],
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in request.children:
            value = _named_symbol(symbols, child.name)
            if value is None:
                raise ContextProjectionError(
                    "context.projection.symbol_missing",
                    f"planned symbol key {child.name!r} is unavailable",
                )
            fields.append(ProjectedField(child.name, ProjectedScalar(value)))
        return _object(fields)

    def _project_dependency(
        self,
        source: GeneratedDependency,
        request: RequestedField,
    ) -> ProjectedObject:
        producer = _artifact(self.session, source.producer_file)
        fields = self._project_artifact_reference(
            producer,
            source.producer_symbols,
            source.producer.template,
            request,
            ContextTypeRef("generated-dependency"),
        )
        for child in requested_children(request, ContextTypeRef("generated-dependency")):
            if child.name == "target":
                fields.append(
                    ProjectedField(
                        "target",
                        self._subject_link(source.producer.subject, child),
                    )
                )
            elif child.name == "pack":
                fields.append(ProjectedField("pack", ProjectedScalar(producer.pack_key)))
            elif child.name == "slot":
                fields.append(
                    ProjectedField(
                        "slot",
                        ProjectedNull() if source.slot is None else ProjectedScalar(source.slot),
                    )
                )
            elif child.name == "is_self":
                fields.append(
                    ProjectedField(
                        "is_self",
                        ProjectedScalar(source.producer_file == self.session.artifact.identity),
                    )
                )
        return _object(fields)

    def project_generated(
        self, subject_ref: str | None, request: RequestedField
    ) -> ProjectedObject:
        """The current file's planned dependencies that represent one subject."""

        matching = (
            ()
            if subject_ref is None
            else _distinct_producers(
                tuple(
                    item
                    for item in self.session.artifact.generated_dependencies
                    if item.producer.subject.ref == subject_ref
                )
            )
        )
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("generated-representations")):
            if child.name == "all":
                fields.append(ProjectedField("all", self._dependencies(matching, child)))
            elif child.name == "same_pack":
                same = tuple(item for item in matching if item.slot is None)
                fields.append(ProjectedField("same_pack", self._dependencies(same, child)))
            elif child.name in _SLOT_FIELDS:
                slot = _SLOT_FIELDS[child.name]
                found = [item for item in matching if item.slot == slot]
                if len(found) > 1:
                    raise ContextProjectionError(
                        "context.projection.representation_ambiguous",
                        f"subject {subject_ref!r} has {len(found)} representations through "
                        f"slot {slot!r}; read generated.all instead",
                    )
                fields.append(
                    ProjectedField(
                        child.name,
                        ProjectedNull() if not found else self._project_dependency(found[0], child),
                    )
                )
        return _object(fields)

    def _dependencies(
        self, items: tuple[GeneratedDependency, ...], request: RequestedField
    ) -> ProjectedCollection:
        return ProjectedCollection(tuple(self._project_dependency(item, request) for item in items))

    def _project_dependency_groups(
        self, dependencies: tuple[GeneratedDependency, ...], request: RequestedField
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("file-dependency-groups")):
            if child.name == "same_pack":
                group = tuple(item for item in dependencies if item.slot is None)
            else:
                group = tuple(
                    item for item in dependencies if item.slot == _SLOT_FIELDS[child.name]
                )
            fields.append(ProjectedField(child.name, self._dependencies(group, child)))
        return _object(fields)

    def _project_export(
        self,
        source: ExportEdge,
        request: RequestedField,
    ) -> ProjectedObject:
        producer = _artifact(self.session, source.producer)
        return _object(
            self._project_artifact_reference(
                producer,
                source.producer_symbols,
                source.producer_template,
                request,
                ContextTypeRef("generated-artifact-reference"),
            )
        )

    def _project_artifact_reference(
        self,
        producer: PlannedFileArtifact,
        symbols: tuple[PlannedSymbol, ...],
        template: str | None,
        request: RequestedField,
        context_type: ContextTypeRef,
    ) -> list[ProjectedField]:
        return planning_reference._project_artifact_reference(
            self, producer, symbols, template, request, context_type
        )

    def _project_generated_path(
        self,
        producer: PlannedFileArtifact,
        request: RequestedField,
    ) -> ProjectedObject:
        import_root: str | None = None
        prefixed: str | None = None
        requested_names = {
            child.name
            for child in requested_children(request, ContextTypeRef("generated-artifact-path"))
        }
        if requested_names & {"import_root", "prefixed"}:
            planned_pack = next(
                (item for item in self.session.plan.packs if item.activation == producer.pack),
                None,
            )
            if planned_pack is None:
                raise ContextProjectionError(
                    "context.projection.pack_missing",
                    f"planned pack {producer.pack!r} is unavailable",
                )
            addressing = self._addressing(
                producer.pack, producer.destination_name or planned_pack.destination_name
            )
            if addressing is not None:
                import_root, prefixed = _address(*addressing, producer.workspace_path)
        values = {
            "pack": producer.pack_path,
            "workspace": producer.workspace_path,
            "relative": _relative_path(
                self.session.artifact.workspace_path,
                producer.workspace_path,
            ),
            "import_root": import_root,
            "prefixed": prefixed,
        }
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("generated-artifact-path")):
            value = values[child.name]
            fields.append(
                ProjectedField(
                    child.name,
                    ProjectedNull() if value is None else ProjectedScalar(value),
                )
            )
        return _object(fields)

    def _subject_link(
        self,
        subject: SubjectIdentity,
        request: RequestedField,
    ) -> ProjectedObject:
        return project_semantic_link(
            SemanticLinkSource(
                id=subject.stable_id,
                subject=subject.subject,
                name=subject.local_name,
            ),
            request,
            self.names,
        )
