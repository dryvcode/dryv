from __future__ import annotations

from dryv.engine.contracts.semantic import Dependency, DryvIR, IRInspection, ProjectionLineage

from .definitions import _inspect_definitions
from .expressions import _inspect_expressions
from .interactions import _inspect_interactions
from .orchestration import _inspect_orchestration
from .scopes import _inspect_scopes


def inspect_runtime_ir(ir: DryvIR) -> IRInspection:
    """Derive deterministic explainability metadata from canonical Runtime IR."""

    dependencies: list[Dependency] = []
    lineage: list[ProjectionLineage] = []

    _inspect_definitions(ir, dependencies, lineage)
    _inspect_expressions(ir, dependencies)
    _inspect_interactions(ir, dependencies)
    _inspect_orchestration(ir, dependencies)
    group_scopes, application_scopes = _inspect_scopes(ir)

    dependency_map = {(item.source, item.target, item.reason): item for item in dependencies}
    lineage_map = {(item.field, item.source): item for item in lineage}
    return IRInspection(
        dependencies=sorted(
            dependency_map.values(),
            key=lambda item: (item.source, item.target, item.reason),
        ),
        lineage=sorted(lineage_map.values(), key=lambda item: (item.field, item.source)),
        group_scopes=group_scopes,
        application_scopes=application_scopes,
    )
