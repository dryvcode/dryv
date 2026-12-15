from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import (
    Operation,
    OperationFailureField,
    OperationScopeBinding,
)
from dryv.engine.contracts.semantic.behavior.ports import ValuePort
from dryv.engine.contracts.semantic.foundation.refs import (
    PolicyRef,
    SchemaFieldRef,
    SchemaRef,
    ValueRef,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.semantic.operations import (
    InputField,
    operation_input_fields,
)
from dryv.engine.modules.semantic.schemas import effective_fields

from .behavior_base import _object, _optional
from .behavior_operation_emissions import project_emissions
from .behavior_operation_execution import BehaviorOperationExecutionProjector
from .behavior_selections import persistence_selections as persistence_selections
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, RequestedRoot, requested_children
from .session_error import ContextProjectionError


class BehaviorOperationProjector(BehaviorOperationExecutionProjector):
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
            if child.name == "role":
                fields.append(ProjectedField("role", _optional(source.role)))
            elif child.name == "input":
                fields.append(ProjectedField("input", self._project_input(source, child)))
            elif child.name == "output":
                fields.append(ProjectedField("output", self._project_output(source, child)))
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
            elif child.name == "persistence":
                if (
                    source.query is None
                    and source.mutation is None
                    and (source.effects is None or source.effects.transaction != "participant")
                ):
                    fields.append(ProjectedField("persistence", ProjectedNull()))
                else:
                    try:
                        plan = persistence_plan(
                            self.session.ir, identity.ref.removeprefix("#/operations/"), source
                        )
                        if (
                            plan.atomic is not None
                            and not self.session.pack_document.capabilities.transaction_queries
                        ):
                            raise ValueError("pack must declare transaction_queries support")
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

    def _project_scope(self, source: Operation, request: RequestedField) -> ProjectedObject:
        assert source.scope is not None
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-scope")):
            if child.name == "bindings":
                fields.append(
                    ProjectedField(
                        "bindings",
                        ProjectedCollection(
                            tuple(
                                self._project_scope_binding(binding, child)
                                for binding in source.scope.bindings
                            )
                        ),
                    )
                )
            elif child.name == "client_fields":
                fields.append(
                    ProjectedField(
                        "client_fields",
                        ProjectedCollection(
                            tuple(
                                self._project_scope_client_field(port, name, child)
                                for port, name in self._scope_client_fields(source)
                            )
                        ),
                    )
                )
        return _object(fields)

    def _project_scope_binding(
        self, binding: OperationScopeBinding, request: RequestedField
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-scope-binding")):
            if child.name == "target":
                fields.append(
                    ProjectedField(
                        "target",
                        ProjectedNull()
                        if binding.through or binding.any_of
                        else self._project_scope_field(
                            binding.target, child, "operation-scope-target"
                        ),
                    )
                )
            elif child.name in {"related", "alternative"}:
                present = (
                    binding.any_of is True
                    if child.name == "alternative"
                    else bool(binding.through) and binding.any_of is None
                )
                fields.append(
                    ProjectedField(
                        child.name,
                        self._project_scope_related(binding, child) if present else ProjectedNull(),
                    )
                )
            elif child.name == "source":
                source_fields: list[ProjectedField] = []
                for requested in requested_children(
                    child, ContextTypeRef("operation-scope-source")
                ):
                    if requested.name == "policy":
                        source_fields.append(
                            ProjectedField(
                                "policy",
                                project_semantic_link(
                                    semantic_link_source(binding.source.policy.ref),
                                    requested,
                                    self.names,
                                ),
                            )
                        )
                    elif requested.name == "name":
                        source_fields.append(
                            ProjectedField(
                                "name", self.names.project(binding.source.name, requested)
                            )
                        )
                    elif requested.name == "value":
                        policy_name = binding.source.policy.ref.removeprefix("#/policies/")
                        policy = self.session.ir.policies.get(policy_name)
                        provided = (
                            None
                            if policy is None
                            or policy.context is None
                            or policy.context.provides is None
                            else policy.context.provides.get(binding.source.name)
                        )
                        if provided is None:
                            raise ContextProjectionError(
                                "context.projection.scope_source_missing",
                                f"Policy {binding.source.policy.ref!r} does not provide "
                                f"{binding.source.name!r}",
                            )
                        source_fields.append(
                            ProjectedField(
                                "value", self.semantic.project_value_ref(provided, requested)
                            )
                        )
                fields.append(ProjectedField("source", _object(source_fields)))
        return _object(fields)

    def _project_scope_field(
        self, source: SchemaFieldRef, request: RequestedField, context: str
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef(context)):
            if child.name == "schema":
                link = semantic_link_source(source.ref)
                fields.append(
                    ProjectedField("schema", project_semantic_link(link, child, self.names))
                )
            elif child.name == "field":
                fields.append(ProjectedField("field", self.names.project(source.field, child)))
        return _object(fields)

    def _project_scope_related(
        self, binding: OperationScopeBinding, request: RequestedField
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-scope-related")):
            if child.name == "through":
                steps = tuple(
                    self._project_scope_field(step.field, child, "operation-scope-step")
                    for step in binding.through or []
                )
                fields.append(ProjectedField("through", ProjectedCollection(steps)))
            elif child.name == "target":
                fields.append(
                    ProjectedField(
                        "target",
                        self._project_scope_field(binding.target, child, "operation-scope-target"),
                    )
                )
        return _object(fields)

    def _scope_client_fields(self, operation: Operation) -> tuple[tuple[str | None, str], ...]:
        assert operation.scope is not None
        candidates: dict[tuple[str | None, str], tuple[str, str]] = {}
        declared = operation.input
        if declared is None:
            return ()
        schema_values: tuple[tuple[str | None, ValueRef], ...]
        if declared.schema_ is not None:
            schema_values = ((None, declared.schema_),)
        else:
            schema_values = tuple(
                (field.name, field.value)
                for field in operation_input_fields(self.session.ir, operation)
                if isinstance(field.value, SchemaRef)
            )
        for port_name, value in schema_values:
            if not isinstance(value, SchemaRef):
                continue
            input_schema = value.ref.removeprefix("#/schemas/")
            input_fields = effective_fields(self.session.ir, input_schema)
            for binding in operation.scope.bindings:
                target_schema = binding.target.ref.removeprefix("#/schemas/")
                target = self._field_lineage(target_schema, binding.target.field)
                for alias, _field in input_fields:
                    lineage = self._field_lineage(input_schema, alias)
                    if lineage is not None and lineage == target:
                        candidates[(port_name, alias)] = lineage
        return tuple(
            sorted(
                candidates,
                key=lambda item: (item[0] or "", item[1]),
            )
        )

    def _field_lineage(
        self,
        schema_name: str,
        field_name: str,
        seen: frozenset[str] = frozenset(),
    ) -> tuple[str, str] | None:
        if schema_name in seen:
            return None
        schema = self.session.ir.schemas.get(schema_name)
        if schema is None:
            return None
        if field_name in schema.fields:
            return (f"#/schemas/{schema_name}", field_name)
        if schema.projection is not None:
            mapping = schema.projection.fields.get(field_name)
            if mapping is not None:
                source_name = schema.projection.source.ref.removeprefix("#/schemas/")
                return self._field_lineage(source_name, mapping.source_field, seen | {schema_name})
        if schema.extends is not None:
            parent = schema.extends.ref.removeprefix("#/schemas/")
            return self._field_lineage(parent, field_name, seen | {schema_name})
        return None

    def _project_scope_client_field(
        self, port: str | None, name: str, request: RequestedField
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-scope-client-field")):
            if child.name == "port":
                fields.append(
                    ProjectedField(
                        "port", ProjectedNull() if port is None else self.names.project(port, child)
                    )
                )
            elif child.name == "name":
                fields.append(ProjectedField("name", self.names.project(name, child)))
        return _object(fields)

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
            elif child.name == "nullable":
                nullable = item.field is not None and item.field.nullable is True
                fields.append(ProjectedField("nullable", ProjectedScalar(nullable)))
            elif child.name == "array":
                fields.append(
                    ProjectedField(
                        "array",
                        ProjectedNull()
                        if item.field is None or item.field.array is None
                        else self.semantic.project_array_bounds(item.field.array, child),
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

    def _project_requirement(
        self, group: list[PolicyRef], request: RequestedField
    ) -> ProjectedObject:
        return _object(
            [
                ProjectedField(
                    "any_of",
                    ProjectedCollection(
                        tuple(
                            project_semantic_link(semantic_link_source(item.ref), child, self.names)
                            for item in group
                        )
                    ),
                )
                for child in requested_children(
                    request, ContextTypeRef("operation-policy-requirement")
                )
                if child.name == "any_of"
            ]
        )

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

    def _project_access(
        self,
        source: Operation,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-access")):
            if child.name == "authenticated":
                fields.append(
                    ProjectedField("authenticated", ProjectedScalar(source.access.authenticated))
                )
            elif child.name == "policies":
                fields.append(
                    ProjectedField(
                        "policies",
                        ProjectedCollection(
                            tuple(
                                self._project_requirement(group, child)
                                for group in source.access.requirements()
                            )
                        ),
                    )
                )
        return _object(fields)

    def _project_operation_facets(
        self,
        identity: SubjectIdentity,
        source: Operation,
        request: RequestedField,
    ) -> ProjectedObject:
        raise NotImplementedError
