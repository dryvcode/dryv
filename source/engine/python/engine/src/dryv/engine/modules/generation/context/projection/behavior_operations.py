from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import (
    Operation,
    OperationFailureField,
)
from dryv.engine.contracts.semantic.behavior.paging import OperationPaging
from dryv.engine.contracts.semantic.behavior.ports import ValuePort
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.persistence.data_steps import require_transaction_support
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.semantic.operations import (
    InputField,
    operation_input_fields,
    unknown_properties,
)

from .application_navigation import project_relay
from .application_scope import active_application
from .behavior_base import _object, _optional
from .behavior_operation_emissions import project_emissions
from .behavior_operation_scope import OperationScopeProjector
from .behavior_selections import persistence_selections as persistence_selections
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .planning_file import name_shared
from .read_plan import mirror, project_context_model
from .requests import RequestedField, RequestedRoot, requested_children
from .session_error import ContextProjectionError


class BehaviorOperationProjector(OperationScopeProjector):
    def project_operation(
        self,
        identity: SubjectIdentity,
        source: Operation,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("operation"))
        fields, handled = self._metadata(identity, source, request, "operation")
        for child in children:
            if child.name in handled:
                continue
            if child.name == "name_shared":
                fields.append(
                    ProjectedField(
                        "name_shared", ProjectedScalar(name_shared(self.session, identity))
                    )
                )
            elif child.name in {"input_json_schema", "output_json_schema"}:
                from dryv.engine.modules.generation.execution.rpc_schemas import rpc_schema

                try:
                    document = (
                        rpc_schema(
                            self.session.ir, source, output=child.name == "output_json_schema"
                        )
                        if source.facets.rpc
                        else None
                    )
                except ValueError as error:
                    raise ContextProjectionError(
                        "rpc.schema.unsupported", f"{identity.ref}: {error}"
                    ) from error
                fields.append(ProjectedField(child.name, _optional(document)))
            elif child.name == "participants":
                from dryv.engine.modules.semantic.transactions import transaction_participants

                ir = self.session.ir
                participants = tuple(
                    self.project_operation(
                        SubjectIdentity(subject="operation", ref=ref),
                        ir.operations[ref.removeprefix("#/operations/")],
                        child,
                    )
                    for ref in transaction_participants(ir, source)
                )
                fields.append(ProjectedField(child.name, ProjectedCollection(participants)))
            elif child.name == "implementation":
                bindings = self.session.usage.packs[self.session.pack.activation].implementations
                role = next(
                    (item.role for item in bindings if item.operation.ref == identity.ref), None
                )
                fields.append(ProjectedField("implementation", _optional(role)))
            elif child.name == "role":
                fields.append(ProjectedField("role", _optional(source.role)))
            elif child.name == "input":
                fields.append(ProjectedField("input", self._project_input(source, child)))
            elif child.name == "output":
                fields.append(ProjectedField("output", self._project_output(source, child)))
            elif child.name == "failure_set":
                refs = sorted({item.ref for item in source.failures})
                fields.append(
                    ProjectedField(
                        "failure_set",
                        ProjectedCollection(tuple(ProjectedScalar(ref) for ref in refs)),
                    )
                )
            elif child.name == "failures":
                fields.append(
                    ProjectedField(
                        "failures",
                        ProjectedCollection(
                            tuple(
                                project_semantic_link(
                                    semantic_link_source(item.ref), child, self.names
                                )
                                for item in source.failures
                            )
                        ),
                    )
                )
            elif child.name == "failure_fields":
                fields.append(
                    ProjectedField(
                        "failure_fields",
                        ProjectedCollection(
                            tuple(
                                self._project_failure_field(item, child)
                                for item in source.failure_fields or []
                            )
                        ),
                    )
                )
            elif child.name == "emits":
                fields.append(
                    ProjectedField(
                        "emits",
                        ProjectedCollection(
                            tuple(
                                project_semantic_link(
                                    semantic_link_source(item.ref), child, self.names
                                )
                                for item in source.emits
                            )
                        ),
                    )
                )
            elif child.name == "emissions":
                fields.append(
                    ProjectedField(
                        "emissions",
                        project_emissions(
                            self.session.ir, self.names, self.semantic, source, child
                        ),
                    )
                )
            elif child.name == "relay":
                pack_key = self.session.pack.activation
                relay = None
                if (
                    self.session.usage.application_for_pack(pack_key) is not None
                    and self.session.usage.packs[pack_key].operations != "consumed"
                ):
                    _, application = active_application(self.session)
                    relay = next(
                        (
                            item
                            for item in application.relays or ()
                            if item.operation.ref == identity.ref
                        ),
                        None,
                    )
                fields.append(
                    ProjectedField(
                        "relay",
                        ProjectedNull()
                        if relay is None
                        else project_relay(relay, child, self.names),
                    )
                )
            elif child.name == "across":
                fields.append(
                    ProjectedField(
                        "across",
                        ProjectedCollection(
                            tuple(
                                project_semantic_link(
                                    semantic_link_source(item.ref), child, self.names
                                )
                                for item in source.across or ()
                            )
                        ),
                    )
                )
            elif child.name == "access":
                fields.append(ProjectedField("access", self._project_access(source, child)))
            elif child.name == "scope":
                fields.append(
                    ProjectedField(
                        "scope",
                        ProjectedNull()
                        if source.scope is None
                        else self._project_scope(source, child),
                    )
                )
            elif child.name == "paging":
                fields.append(
                    ProjectedField(
                        "paging",
                        ProjectedNull()
                        if source.paging is None
                        else self._project_paging(source.paging, child),
                    )
                )
            elif child.name == "owns_output":
                fields.append(ProjectedField("owns_output", _optional(source.owns_output)))
            elif child.name == "cost":
                fields.append(ProjectedField("cost", _optional(source.cost)))
            elif child.name == "owns":
                fields.append(ProjectedField("owns", _optional(source.owns)))
            elif child.name == "read":
                fields.append(
                    ProjectedField("read", self._project_plan(identity, source, child, write=False))
                )
            elif child.name == "write":
                fields.append(
                    ProjectedField("write", self._project_plan(identity, source, child, write=True))
                )
            elif child.name == "persistence":
                if (
                    source.query is None
                    and not any(
                        item.operation.ref == identity.ref and item.role == "service"
                        for item in self.session.usage.packs[
                            self.session.pack.activation
                        ].implementations
                    )
                    and source.mutation is None
                    and (source.effects is None or source.effects.transaction != "participant")
                ):
                    fields.append(ProjectedField("persistence", ProjectedNull()))
                else:
                    try:
                        plan = persistence_plan(
                            self.session.ir, identity.ref.removeprefix("#/operations/"), source
                        )
                        require_transaction_support(
                            [plan], self.session.pack_document.capabilities, "pack"
                        )
                        if self.session.pack_document.capabilities.backend is not None:
                            from dryv.engine.modules.generation.persistence.capabilities import (
                                validate_backend_operation,
                            )

                            validate_backend_operation(
                                self.session.ir,
                                identity.ref,
                                self.session.pack_document.capabilities.backend,
                            )
                        activation = self.session.usage.packs[self.session.pack.activation]
                        from dryv.engine.modules.generation.persistence.bindings import (
                            bind_implementations,
                        )

                        plan = bind_implementations(plan, activation.implementations)
                        # Unset plan fields are omitted rather than padded with null, so
                        # generated configs carry only what the operation declares. Literal
                        # null values stay: they are CanonicalValue instances, not None.
                        document = plan.model_dump_json(by_alias=True, exclude_none=True)
                    except ValueError as error:
                        raise ContextProjectionError(
                            "persistence.unsupported", str(error)
                        ) from error
                    fields.append(
                        ProjectedField(
                            "persistence",
                            _object(
                                [
                                    ProjectedField("document", ProjectedScalar(document))
                                    if requested.name == "document"
                                    else ProjectedField("selections", persistence_selections(plan))
                                    for requested in requested_children(
                                        child, ContextTypeRef("persistence")
                                    )
                                    if requested.name in {"document", "selections"}
                                ]
                            ),
                        )
                    )
            elif child.name == "execution":
                fields.append(ProjectedField("execution", self._project_execution(source, child)))
            elif child.name == "facets":
                fields.append(
                    ProjectedField(
                        "facets", self._project_operation_facets(identity, source, child)
                    )
                )
            else:
                self._unsupported("OperationContext", child.name)
        return _object(fields)

    def _project_plan(
        self, identity: SubjectIdentity, source: Operation, request: RequestedField, *, write: bool
    ) -> ProjectedValue:
        if (source.mutation if write else source.query) is None:
            return ProjectedNull()
        try:
            plan = persistence_plan(
                self.session.ir, identity.ref.removeprefix("#/operations/"), source
            )
        except ValueError as error:
            raise ContextProjectionError("persistence.unsupported", str(error)) from error
        part = plan.write if write else plan.read
        if part is None:
            return ProjectedNull()
        return project_context_model(mirror(part), request)

    def _project_input(
        self, source: Operation, request: RequestedField
    ) -> ProjectedObject | ProjectedNull:
        declared = source.input
        if declared is None:
            return ProjectedNull()
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-input")):
            if child.name == "kind":
                kind = "schema" if declared.schema_ is not None else "fields"
                fields.append(ProjectedField("kind", ProjectedScalar(kind)))
            elif child.name == "unknown_properties":
                fields.append(
                    ProjectedField(
                        "unknown_properties",
                        _optional(unknown_properties(self.session.ir, declared)),
                    )
                )
            elif child.name == "value":
                fields.append(
                    ProjectedField(
                        "value",
                        ProjectedNull()
                        if declared.schema_ is None
                        else self.semantic.project_value_ref(declared.schema_, child),
                    )
                )
            elif child.name == "fields":
                fields.append(
                    ProjectedField(
                        "fields",
                        ProjectedCollection(
                            tuple(
                                self._project_input_field(item, child)
                                for item in operation_input_fields(self.session.ir, source)
                            )
                        ),
                    )
                )
        return _object(fields)

    def _project_input_field(self, item: InputField, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("input-field")):
            if child.name == "name":
                fields.append(ProjectedField("name", self.names.project(item.name, child)))
            elif child.name == "value":
                fields.append(
                    ProjectedField(
                        "value",
                        ProjectedNull()
                        if item.value is None
                        else self.semantic.project_value_ref(item.value, child),
                    )
                )
            elif child.name == "optional":
                fields.append(ProjectedField("optional", ProjectedScalar(item.optional)))
            elif child.name == "sensitive":
                fields.append(ProjectedField("sensitive", ProjectedScalar(item.sensitive)))
            elif child.name == "stream":
                fields.append(ProjectedField("stream", ProjectedScalar(item.stream)))
            elif child.name == "nullable":
                nullable = item.field is not None and item.field.nullable is True
                fields.append(ProjectedField("nullable", ProjectedScalar(nullable)))
            elif child.name == "array":
                fields.append(
                    ProjectedField(
                        "array",
                        ProjectedNull()
                        if item.array is None
                        else self.semantic.project_array_bounds(item.array, child),
                    )
                )
        return _object(fields)

    def _project_output(
        self, source: Operation, request: RequestedField
    ) -> ProjectedObject | ProjectedNull:
        if source.output is None:
            return ProjectedNull()
        output = source.output
        return _object(
            [
                ProjectedField(
                    child.name,
                    self.semantic.project_value_ref(output.value, child)
                    if child.name == "value"
                    else ProjectedScalar(output.stream is True)
                    if child.name == "stream"
                    else ProjectedNull()
                    if output.array is None
                    else self.semantic.project_array_bounds(output.array, child),
                )
                for child in requested_children(request, ContextTypeRef("operation-output"))
            ]
        )

    # Workflows keep positional ports.
    def _project_ports(
        self,
        _owner_ref: str,
        direction: str,
        source: list[ValuePort],
        request: RequestedField,
    ) -> ProjectedCollection:
        items = []
        for index, port in enumerate(source):
            item_fields: list[ProjectedField] = []
            for child in requested_children(request, ContextTypeRef("value-port")):
                if child.name == "index":
                    item_fields.append(ProjectedField("index", ProjectedScalar(index)))
                elif child.name == "name":
                    item_fields.append(
                        ProjectedField(
                            "name",
                            self.names.project(port.name or f"{direction}_{index}", child),
                        )
                    )
                elif child.name == "value":
                    item_fields.append(
                        ProjectedField("value", self.semantic.project_value_ref(port.value, child))
                    )
            items.append(_object(item_fields))
        return ProjectedCollection(tuple(items))

    def _project_paging(self, paging: OperationPaging, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-paging")):
            if child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(paging.kind)))
            elif child.name == "default_limit":
                fields.append(ProjectedField("default_limit", _optional(paging.default_limit)))
            elif child.name == "max_limit":
                fields.append(ProjectedField("max_limit", ProjectedScalar(paging.max_limit)))
            elif child.name in {"inputs", "outputs"}:
                roles = paging.inputs if child.name == "inputs" else paging.outputs
                fields.append(
                    ProjectedField(
                        child.name,
                        ProjectedCollection(
                            tuple(
                                _object(
                                    [
                                        ProjectedField(item.name, ProjectedScalar(value))
                                        for item in requested_children(
                                            child, ContextTypeRef("operation-paging-field")
                                        )
                                        for value in ((role if item.name == "role" else name),)
                                    ]
                                )
                                for role, name in sorted(roles.items())
                            )
                        ),
                    )
                )
        return _object(fields)

    def _project_failure_field(
        self, source: OperationFailureField, request: RequestedField
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-failure-field")):
            if child.name == "failure":
                link = semantic_link_source(source.failure.ref)
                fields.append(
                    ProjectedField("failure", project_semantic_link(link, child, self.names))
                )
            elif child.name == "input":
                fields.append(
                    ProjectedField("input", self.project_operation_port_link(source.input, child))
                )
        return _object(fields)

    def _project_operation_facets(
        self,
        identity: SubjectIdentity,
        source: Operation,
        request: RequestedField,
    ) -> ProjectedObject:
        raise NotImplementedError
