from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .planning import PlanningContextProjector


from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import (
    PlannedFileArtifact,
    PlannedSymbol,
)

from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedScalar,
)
from .planning_values import (
    _primary_symbol,
)
from .requests import RequestedField, requested_children


def _project_artifact_reference(
    self: PlanningContextProjector,
    producer: PlannedFileArtifact,
    symbols: tuple[PlannedSymbol, ...],
    template: str | None,
    request: RequestedField,
    context_type: ContextTypeRef,
) -> list[ProjectedField]:
    fields: list[ProjectedField] = []
    for child in requested_children(request, context_type):
        if child.name in {"target", "pack", "slot"}:
            continue  # dependency-only fields, projected by _project_dependency
        if child.name == "template":
            fields.append(
                ProjectedField(
                    "template",
                    ProjectedNull() if template is None else ProjectedScalar(template),
                )
            )
        elif child.name == "path":
            fields.append(
                ProjectedField(
                    "path",
                    self._project_generated_path(producer, child),
                )
            )
        elif child.name == "symbol":
            symbol = _primary_symbol(symbols)
            fields.append(
                ProjectedField(
                    "symbol",
                    ProjectedNull() if symbol is None else ProjectedScalar(symbol),
                )
            )
        elif child.name == "symbols":
            fields.append(ProjectedField("symbols", self._project_symbols(symbols, child)))
        elif child.name == "subjects":
            fields.append(
                ProjectedField(
                    "subjects",
                    ProjectedCollection(
                        tuple(
                            self._subject_link(subject, child)
                            for subject in producer.represented_subjects
                        )
                    ),
                )
            )
    return fields
