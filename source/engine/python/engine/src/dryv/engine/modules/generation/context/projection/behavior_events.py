from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import (
    Event,
    EventOperationListener,
    Failure,
    LiveDelivery,
    OperationScopeBinding,
)
from dryv.engine.contracts.semantic.foundation.refs import PolicyRef
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.semantic.schemas import effective_field

from .behavior_base import _object
from .behavior_expressions import BehaviorExpressionProjector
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


class BehaviorEventProjector(BehaviorExpressionProjector):
    def project_failure(
        self,
        identity: SubjectIdentity,
        source: Failure,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("failure"))
        fields, handled = self._metadata(identity, source, request, "failure")
        for child in children:
            if child.name in handled:
                continue
            if child.name == "code":
                fields.append(ProjectedField("code", ProjectedScalar(source.code)))
            elif child.name == "payload":
                fields.append(
                    ProjectedField(
                        "payload",
                        ProjectedNull()
                        if source.payload is None
                        else self.semantic.project_type(source.payload, child),
                    )
                )
            else:
                self._unsupported("FailureContext", child.name)
        return _object(fields)

    def project_event(
        self,
        identity: SubjectIdentity,
        source: Event,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("event"))
        fields, handled = self._metadata(identity, source, request, "event")
        for child in children:
            if child.name in handled:
                continue
            if child.name == "payload":
                fields.append(
                    ProjectedField(
                        "payload",
                        ProjectedNull()
                        if source.payload is None
                        else self.semantic.project_value_ref(source.payload, child),
                    )
                )
            elif child.name == "delivery":
                fields.append(ProjectedField("delivery", ProjectedScalar(source.delivery)))
            elif child.name == "live":
                fields.append(
                    ProjectedField(
                        "live",
                        ProjectedNull() if source.live is None else self._live(source.live, child),
                    )
                )
            elif child.name == "listeners":
                items = []
                for listener in source.listeners:
                    item_fields: list[ProjectedField] = []
                    for requested in requested_children(child, ContextTypeRef("event-listener")):
                        if requested.name == "kind":
                            item_fields.append(
                                ProjectedField("kind", ProjectedScalar(listener.kind))
                            )
                        elif requested.name == "target":
                            ref = (
                                listener.operation.ref
                                if isinstance(listener, EventOperationListener)
                                else listener.workflow.ref
                            )
                            item_fields.append(
                                ProjectedField(
                                    "target",
                                    project_semantic_link(
                                        semantic_link_source(ref),
                                        requested,
                                        self.names,
                                    ),
                                )
                            )
                    items.append(_object(item_fields))
                fields.append(ProjectedField("listeners", ProjectedCollection(tuple(items))))
            else:
                self._unsupported("EventContext", child.name)
        return _object(fields)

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

    def _live(self, source: LiveDelivery, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("live-delivery")):
            if child.name == "path":
                fields.append(ProjectedField("path", ProjectedScalar(source.path)))
            elif child.name == "across":
                fields.append(ProjectedField("across", ProjectedScalar(source.across is True)))
            elif child.name == "policies":
                groups = source.access().requirements()
                fields.append(
                    ProjectedField(
                        "policies",
                        ProjectedCollection(
                            tuple(self._project_requirement(group, child) for group in groups)
                        ),
                    )
                )
            elif child.name == "bindings":
                bindings = source.scope.bindings if source.scope is not None else []
                fields.append(
                    ProjectedField(
                        "bindings",
                        ProjectedCollection(
                            tuple(self._live_binding(binding, child) for binding in bindings)
                        ),
                    )
                )
            else:
                self._unsupported("LiveDeliveryContext", child.name)
        return _object(fields)

    def _live_binding(
        self, binding: OperationScopeBinding, request: RequestedField
    ) -> ProjectedObject:
        source = binding.source
        target = binding.target
        field = effective_field(
            self.session.ir, target.ref.removeprefix("#/schemas/"), target.field
        )
        policy = self.session.ir.policies.get(source.policy.ref.removeprefix("#/policies/"))
        provided = (
            None
            if policy is None or policy.context is None or policy.context.provides is None
            else policy.context.provides.get(source.name)
        )
        if field is None or provided is None:
            raise ContextProjectionError(
                "context.projection.scope_source_missing",
                f"Cannot resolve live scope for {target.ref!r}.{target.field}",
            )
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("live-binding")):
            if child.name == "field":
                fields.append(ProjectedField("field", self.names.project(target.field, child)))
            elif child.name == "policy":
                fields.append(
                    ProjectedField(
                        "policy",
                        project_semantic_link(
                            semantic_link_source(source.policy.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "name":
                fields.append(ProjectedField("name", self.names.project(source.name, child)))
            elif child.name == "value":
                fields.append(
                    ProjectedField("value", self.semantic.project_value_ref(provided, child))
                )
            elif child.name == "any_of":
                fields.append(ProjectedField("any_of", ProjectedScalar(binding.any_of is True)))
            elif child.name == "optional":
                fields.append(ProjectedField("optional", ProjectedScalar(field.optional is True)))
            elif child.name == "nullable":
                fields.append(ProjectedField("nullable", ProjectedScalar(field.nullable is True)))
            else:
                self._unsupported("LiveBindingContext", child.name)
        return _object(fields)
