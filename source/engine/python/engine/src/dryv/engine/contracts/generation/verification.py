"""Inputs to independent verification. None of these records grant execution authority."""

from typing import Literal

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel

from .delivery import ContractFact

State = Literal[
    "missing", "unverified", "incompatible", "stale", "failed", "partial", "verified", "retired"
]


class ReviewProfile(ContractModel):
    """Trusted input supplied by the reviewer, separate from the implementation and run."""

    name: str = Field(min_length=1)
    responsibility: str
    owner: str
    binding: str
    environment: str
    expected: dict[str, list[str]]
    verifier: list[ContractFact] = Field(min_length=1)


class VerificationInputs(ContractModel):
    profile: str
    environment: str
    contract: str
    binding: str
    implementation: str
    verifier: str
    facts: list[ContractFact]


class Observation(ContractModel):
    scenario: str
    passed: bool


class VerificationRun(ContractModel):
    before: VerificationInputs
    after: VerificationInputs
    observations: list[Observation]


class Assessment(ContractModel):
    state: State
    reasons: list[str] = Field(default_factory=list)
