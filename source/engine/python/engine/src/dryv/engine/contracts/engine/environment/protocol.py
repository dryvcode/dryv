from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.common import ContractModel

from .common import ENVIRONMENT_PROTOCOL_VERSION
from .requirements import EnvironmentRequirement
from .results import EnvironmentFailure, EnvironmentSuccessResult


class EnvironmentRequest(ContractModel):
    protocol_version: Literal["dryv.environment/v1alpha1"] = Field(
        default=ENVIRONMENT_PROTOCOL_VERSION,
        validation_alias="protocolVersion",
        serialization_alias="protocolVersion",
    )
    session_id: str = Field(
        validation_alias="sessionId", serialization_alias="sessionId", min_length=1
    )
    build_id: str = Field(validation_alias="buildId", serialization_alias="buildId", min_length=1)
    request_id: str = Field(
        validation_alias="requestId", serialization_alias="requestId", min_length=1
    )
    requirement: EnvironmentRequirement


class EnvironmentResponse(ContractModel):
    protocol_version: Literal["dryv.environment/v1alpha1"] = Field(
        default=ENVIRONMENT_PROTOCOL_VERSION,
        validation_alias="protocolVersion",
        serialization_alias="protocolVersion",
    )
    session_id: str = Field(
        validation_alias="sessionId", serialization_alias="sessionId", min_length=1
    )
    build_id: str = Field(validation_alias="buildId", serialization_alias="buildId", min_length=1)
    request_id: str = Field(
        validation_alias="requestId", serialization_alias="requestId", min_length=1
    )
    result: EnvironmentSuccessResult | None = None
    failure: EnvironmentFailure | None = None

    @model_validator(mode="after")
    def validate_outcome(self) -> Self:
        if (self.result is None) == (self.failure is None):
            raise ValueError("environment response must contain exactly one of result or failure")
        return self
