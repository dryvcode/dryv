from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import (
    Event,
    EventOperationListener,
    Failure,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity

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
