from __future__ import annotations

from typing import TYPE_CHECKING

from dryv.engine.modules.generation.context.models import ContextTypeRef

from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .planning_values import (
    _distinct_import_targets,
    _object,
    _primary_symbol,
)
from .requests import RequestedField, RequestedRoot, requested_children
from .session_error import ContextProjectionError

if TYPE_CHECKING:
    from .planning import PlanningContextProjector


def project_file(
    self: PlanningContextProjector, request: RequestedRoot | RequestedField
) -> ProjectedObject:
    source = self.session.artifact
    fields: list[ProjectedField] = []
    for child in requested_children(request, ContextTypeRef("file")):
        if child.name == "template":
            value: ProjectedValue = (
                ProjectedNull()
                if source.template_key is None
                else ProjectedScalar(source.template_key)
            )
            fields.append(ProjectedField("template", value))
        elif child.name == "mode":
            fields.append(ProjectedField("mode", ProjectedScalar("rendered")))
        elif child.name == "source":
            fields.append(
                ProjectedField(
                    "source",
                    self._project_source(source.source_resource.source_relative_path, child),
                )
            )
        elif child.name == "path":
            fields.append(ProjectedField("path", self._project_file_path(source, child)))
        elif child.name == "symbol":
            symbol = _primary_symbol(source.symbols)
            fields.append(
                ProjectedField(
                    "symbol",
                    ProjectedNull() if symbol is None else ProjectedScalar(symbol),
                )
            )
        elif child.name == "symbols":
            fields.append(
                ProjectedField(
                    "symbols",
                    self._project_symbols(source.symbols, child),
                )
            )
        elif child.name == "dependencies":
            fields.append(
                ProjectedField(
                    "dependencies",
                    ProjectedCollection(
                        tuple(
                            self._project_dependency(item, child)
                            for item in _distinct_import_targets(source.generated_dependencies)
                        )
                    ),
                )
            )
        elif child.name == "dependency_groups":
            fields.append(
                ProjectedField(
                    "dependency_groups",
                    self._project_dependency_groups(
                        _distinct_import_targets(source.generated_dependencies), child
                    ),
                )
            )
        elif child.name == "exports":
            fields.append(
                ProjectedField(
                    "exports",
                    ProjectedCollection(
                        tuple(self._project_export(item, child) for item in source.exports)
                    ),
                )
            )
        else:
            raise ContextProjectionError(
                "context.projection.unsupported",
                f"FileContext field {child.name!r} is unsupported",
            )
    return _object(fields)
