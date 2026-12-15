from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import (
    Operation,
    OperationScopeBinding,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    SchemaFieldRef,
    SchemaRef,
    ValueRef,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.semantic.operations import (
    operation_input_fields,
)
from dryv.engine.modules.semantic.schemas import effective_fields

from .behavior_base import _object
from .behavior_operation_execution import BehaviorOperationExecutionProjector
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
)
from .requests import RequestedField, requested_children
from .session_error import ContextProjectionError


class OperationScopeProjector(BehaviorOperationExecutionProjector):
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
