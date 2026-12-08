from __future__ import annotations

from pydantic import Field

from dryv.engine.contracts.engine.results import GenerationEvidence
from dryv.engine.contracts.semantic.foundation.common import ContractModel


class CheckpointComparisonInput(ContractModel):
    previous: GenerationEvidence
    current: GenerationEvidence
    paths: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
