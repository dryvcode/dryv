from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .facets import _validate_facets
from .views import _validate_views


def validate_interactions(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics = _validate_views(ir)
    diagnostics.extend(_validate_facets(ir))
    return diagnostics
