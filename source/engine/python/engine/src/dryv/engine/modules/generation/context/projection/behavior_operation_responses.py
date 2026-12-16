"""Projects the responses of an HTTP facet."""

from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.contracts.semantic.interfaces.facets import HttpFacet, Representation
from dryv.engine.modules.generation.context.models import ContextTypeRef

from .behavior_base import _object, _optional
from .behavior_operation_headers import project_response_headers
from .behavior_operations import BehaviorOperationProjector
from .classification import project_flags
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, requested_children


def success_status(facet: HttpFacet, operation: Operation) -> int:
    if facet.outputs:
        return facet.outputs[0].response.status
    if operation.output is None:
        return 204
    return 201 if operation.role == "create" else 200


class BehaviorOperationResponseProjector(BehaviorOperationProjector):
    def _http_outputs(self, source: HttpFacet, child: RequestedField) -> ProjectedCollection:
        items = []
        for output_binding in source.outputs:
            output_fields: list[ProjectedField] = []
            for requested in requested_children(child, ContextTypeRef("http-output-binding")):
                if requested.name == "port":
                    output_fields.append(
                        ProjectedField(
                            "port",
                            self.project_operation_port_link(output_binding.port, requested),
                        )
                    )
                elif requested.name == "status":
                    output_fields.append(
                        ProjectedField(
                            "status",
                            ProjectedScalar(output_binding.response.status),
                        )
                    )
                elif requested.name == "exclude":
                    output_fields.append(
                        ProjectedField(
                            "exclude",
                            ProjectedCollection(
                                tuple(
                                    ProjectedScalar(name)
                                    for name in dict.fromkeys(
                                        (
                                            *output_binding.response.exclude,
                                            *(item.field for item in source.issue),
                                        )
                                    )
                                )
                            ),
                        )
                    )
                elif requested.name == "entity_tag":
                    output_fields.append(
                        ProjectedField("entity_tag", _optional(output_binding.response.entity_tag))
                    )
                elif requested.name == "headers":
                    output_fields.append(
                        ProjectedField(
                            "headers", project_response_headers(output_binding, requested)
                        )
                    )
                elif requested.name == "representations":
                    output_fields.append(
                        ProjectedField(
                            "representations",
                            ProjectedCollection(
                                tuple(
                                    self._representation(item, requested)
                                    for item in output_binding.response.representations
                                )
                            ),
                        )
                    )
            items.append(_object(output_fields))
        return ProjectedCollection(tuple(items))

    def _representation(
        self,
        source: Representation,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("representation")):
            if child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "representation-classification",
                            frozenset({source.kind.replace("-", "_")}),
                        ),
                    )
                )
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(source.kind)))
            elif child.name == "media_type":
                fields.append(ProjectedField("media_type", _optional(source.media_type)))
        return _object(fields)
