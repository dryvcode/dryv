from __future__ import annotations

from typing import Literal

from pydantic import Field

from dryv.engine.contracts.semantic.foundation.common import ContractModel


class RuntimeIRDiagnostic(ContractModel):
    severity: Literal["error", "warning"] = "error"
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    path: str = Field(min_length=1)


class RuntimeIRValidationResult(ContractModel):
    valid: bool
    diagnostics: list[RuntimeIRDiagnostic] = Field(default_factory=list)
