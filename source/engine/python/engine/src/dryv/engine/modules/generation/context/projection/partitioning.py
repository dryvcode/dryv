"""Encode typed layout context at the renderer boundary, honoring bounded demand."""

from __future__ import annotations

from pydantic import JsonValue

from dryv.engine.contracts.generation.context.partitioning import TablePartitionContext
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.context.registry import CONTEXT_TYPE_BY_KEY

from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .requests import RequestedField, requested_children


def _project(
    value: JsonValue, request: RequestedField, context_type: ContextTypeRef
) -> ProjectedValue:
    if value is None:
        return ProjectedNull()
    if isinstance(value, list):
        return ProjectedCollection(tuple(_project(item, request, context_type) for item in value))
    if not isinstance(value, dict):
        return ProjectedScalar(value)
    definitions = {field.name: field for field in CONTEXT_TYPE_BY_KEY[context_type.key].fields}
    fields = []
    for child in requested_children(request, context_type):
        definition = definitions[child.name]
        target = definition.targets[0] if definition.targets else context_type
        fields.append(ProjectedField(child.name, _project(value[child.name], child, target)))
    return ProjectedObject(tuple(sorted(fields, key=lambda field: field.name)))


def project_partitioning(
    layouts: list[TablePartitionContext], request: RequestedField
) -> ProjectedCollection:
    return ProjectedCollection(
        tuple(
            _project(layout.model_dump(mode="json"), request, ContextTypeRef("table-partition"))
            for layout in layouts
        )
    )


def project_table_partitioning(
    layout: TablePartitionContext, request: RequestedField
) -> ProjectedValue:
    return _project(layout.model_dump(mode="json"), request, ContextTypeRef("table-partition"))
