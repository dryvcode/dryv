"""Delivery and verification requirements derived from application and pack selection."""

from typing import Literal

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel


class ContractFact(ContractModel):
    ref: str
    digest: str


class Responsibility(ContractModel):
    id: str
    operation: str
    facet: str
    role: Literal[
        "transport",
        "service",
        "repository",
        "provider",
        "policy",
        "worker",
        "verification",
        "client",
        "interface",
    ]
    owner: str
    mode: Literal["generated", "query", "rank", "provider", "service", "delegated", "interface"]
    dependencies: list[str]
    guarantees: list[str]
    symbols: list[str]
    obligations: list[str]
    facts: list[ContractFact]
    contract: str


class DeliveryPlan(ContractModel):
    source: str
    application: str
    required: list[str]
    excluded: list[str]
    responsibilities: list[Responsibility] = Field(default_factory=list)
