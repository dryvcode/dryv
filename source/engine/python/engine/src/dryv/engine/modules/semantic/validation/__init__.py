"""Validate and inspect canonical Dryv Runtime IR semantics."""

from dryv.engine.contracts.semantic import DryvIR

from .definitions import validate_definitions
from .definitions.inheritance import validate_inheritance_graph
from .inspection import inspect_runtime_ir
from .interaction import validate_interactions
from .orchestration import validate_orchestration
from .runtime import RuntimeIRDiagnostic, RuntimeIRValidationResult


def validate_runtime_ir(ir: DryvIR) -> RuntimeIRValidationResult:
    """Validate the complete canonical Runtime IR independently of authoring or packs."""

    diagnostics = validate_inheritance_graph(ir)
    if not diagnostics:
        diagnostics = validate_definitions(ir)
        diagnostics.extend(validate_interactions(ir))
        diagnostics.extend(validate_orchestration(ir))
    unique = {
        (diagnostic.severity, diagnostic.code, diagnostic.path, diagnostic.message): diagnostic
        for diagnostic in diagnostics
    }
    ordered = sorted(
        unique.values(),
        key=lambda item: (item.path, item.severity, item.code, item.message),
    )
    valid = not any(item.severity == "error" for item in ordered)
    return RuntimeIRValidationResult(valid=valid, diagnostics=ordered)


__all__ = [
    "RuntimeIRDiagnostic",
    "RuntimeIRValidationResult",
    "inspect_runtime_ir",
    "validate_runtime_ir",
]
