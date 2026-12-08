from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .application_scope import _validate_application_scopes
from .composition import _validate_composition
from .execution import validate_execution
from .workflows import _validate_workflows


def validate_orchestration(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics = _validate_workflows(ir)
    diagnostics.extend(_validate_composition(ir))
    diagnostics.extend(_validate_application_scopes(ir))
    diagnostics.extend(validate_execution(ir))
    return diagnostics
