from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import PlannedFileArtifact, SubjectIdentity
from dryv.engine.modules.generation.planning.resolution.naming import name_variants
from dryv.engine.modules.generation.planning.selection import reference_name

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
from .session import ProjectionSession
from .session_error import ContextProjectionError

if TYPE_CHECKING:
    from .planning import PlanningContextProjector


def _symbol_shared(planning: PlanningContextProjector, source: PlannedFileArtifact) -> bool:
    symbol = _primary_symbol(source.symbols)
    if symbol is None:
        return False
    counts = planning.session.symbol_counts.get(source.pack)
    if counts is None:
        counts = Counter(
            name
            for artifact in planning.session.plan.artifacts
            if artifact.pack == source.pack
            and (name := _primary_symbol(artifact.symbols)) is not None
        )
        planning.session.symbol_counts[source.pack] = counts
    return counts[symbol] > 1


def _name_shared(planning: PlanningContextProjector, source: PlannedFileArtifact) -> bool:
    if source.template_key is None or len(source.represented_subjects) != 1:
        return False

    return name_shared(planning.session, source.represented_subjects[0])


def name_shared(session: ProjectionSession, member: SubjectIdentity) -> bool:
    """Check all members of this selection, even when each file owns several."""
    source = session.artifact
    if source.template_key is None:
        return False

    def local_name(subject: SubjectIdentity) -> str:
        return name_variants(reference_name(subject.ref)).pascal

    key = (source.pack, source.template_key)
    counts = session.local_names.get(key)
    if counts is None:
        subjects = {
            subject
            for invocation in session.plan.invocations
            if (invocation.pack, invocation.template_key) == key
            for subject in invocation.represented_subjects
        }
        counts = Counter(local_name(subject) for subject in subjects)
        session.local_names[key] = counts
    return counts[local_name(member)] > 1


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
        elif child.name == "symbol_shared":
            fields.append(
                ProjectedField("symbol_shared", ProjectedScalar(_symbol_shared(self, source)))
            )
        elif child.name == "name_shared":
            fields.append(
                ProjectedField("name_shared", ProjectedScalar(_name_shared(self, source)))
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
