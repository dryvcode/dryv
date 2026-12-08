from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, SchemaField
from dryv.engine.contracts.semantic.foundation.refs import ExpressionRef
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .expressions import validate_expression_result
from .refs import _child, _error
from .schema import _effective_field, _field_type
from .values import _matches_field_target


def _validate_field_default(
    ir: DryvIR,
    schema_name: str,
    field_name: str,
    field: SchemaField,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    if field.default is None:
        return diagnostics
    if isinstance(field.default, ExpressionRef):
        expected = _field_type(ir, schema_name, field_name)
        if expected is None:
            diagnostics.append(
                _error(
                    "ir.default.type_mismatch",
                    "computed default cannot target an intrinsic unknown/dynamic field",
                    _child(path, "default"),
                )
            )
            return diagnostics
        diagnostics.extend(
            validate_expression_result(
                ir,
                field.default,
                contexts=None,
                expected=expected,
                path=_child(path, "default"),
                code="ir.default.type_mismatch",
                message=(
                    "computed default expression does not conform to the effective field target"
                ),
            )
        )
        return diagnostics

    effective = _effective_field(ir, schema_name, field_name)
    if effective is not None and _matches_field_target(ir, effective, field.default):
        return diagnostics
    diagnostics.append(
        _error(
            "ir.default.type_mismatch",
            "default value does not conform to the effective field target",
            _child(path, "default"),
        )
    )
    return diagnostics
