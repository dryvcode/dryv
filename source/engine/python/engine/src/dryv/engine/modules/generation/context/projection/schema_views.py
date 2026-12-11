from __future__ import annotations

from typing import TYPE_CHECKING

from dryv.engine.contracts.semantic.definitions.schemas import (
    Schema,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.semantic.storage_views import storage_view

from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedScalar,
)
from .requests import RequestedField, requested_children
from .semantic_base import _object

if TYPE_CHECKING:
    from .semantic_schema import SemanticSchemaProjector


def _project_storage_views(
    self: SemanticSchemaProjector, schema_name: str, source: Schema, request: RequestedField
) -> ProjectedField:
    views = []
    for name, declaration in sorted((source.views or {}).items()):
        view = storage_view(self.session.ir, schema_name, name, declaration)
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("storage-view")):
            if child.name == "name":
                fields.append(ProjectedField("name", self.names.project(view.name, child)))
            elif child.name == "namespace":
                fields.append(ProjectedField("namespace", ProjectedScalar(view.namespace)))
            elif child.name == "materialized":
                fields.append(ProjectedField("materialized", ProjectedScalar(view.materialized)))
            elif child.name == "columns":
                fields.append(
                    ProjectedField(
                        "columns",
                        ProjectedCollection(
                            tuple(
                                _object(
                                    [
                                        ProjectedField(
                                            part.name,
                                            self.names.project(
                                                column.name
                                                if part.name == "name"
                                                else column.field,
                                                part,
                                            ),
                                        )
                                        for part in requested_children(
                                            child, ContextTypeRef("storage-view-column")
                                        )
                                    ]
                                )
                                for column in view.columns
                            )
                        ),
                    )
                )
            elif child.name == "where":
                predicate = view.where
                projected = (
                    ProjectedNull()
                    if predicate is None
                    else _object(
                        [
                            ProjectedField(
                                part.name,
                                self.names.project(predicate.field, part)
                                if part.name == "field"
                                else ProjectedScalar(predicate.is_null),
                            )
                            for part in requested_children(
                                child, ContextTypeRef("storage-view-predicate")
                            )
                        ]
                    )
                )
                fields.append(ProjectedField("where", projected))
        views.append(_object(fields))
    return ProjectedField("views", ProjectedCollection(tuple(views)))
