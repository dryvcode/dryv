"""Validate and inspect canonical Dryv Runtime IR semantics."""

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.operation_bases import resolve_operation_bases
from dryv.engine.modules.semantic.scope_bases import resolve_scope_bases

from .definitions import validate_definitions
from .definitions.inheritance import validate_inheritance_graph
from .definitions.operation_bases import validate_operation_bases
from .definitions.scope_bases import validate_scope_bases
from .inspection import inspect_runtime_ir
from .interaction import validate_interactions
from .orchestration import validate_orchestration
from .runtime import RuntimeIRDiagnostic, RuntimeIRValidationResult


def validate_runtime_ir(ir: DryvIR) -> RuntimeIRValidationResult:
    """Validate the complete canonical Runtime IR independently of authoring or packs."""

    diagnostics = [
        *validate_inheritance_graph(ir),
        *validate_operation_bases(ir),
        *validate_scope_bases(ir),
    ]
    if not diagnostics:
        effective = resolve_scope_bases(resolve_operation_bases(ir))
        diagnostics = validate_definitions(effective)
        diagnostics.extend(validate_interactions(effective))
        diagnostics.extend(validate_orchestration(effective))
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
