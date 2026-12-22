from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.usage import Duration


class StreamResume(ContractModel):
    """How a caller continues after a connection ends. `cursor` names the non-streamed input field
    that carries the last position the caller received."""

    kind: Literal["reopen", "cursor"]
    cursor: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def cursor_shape(self) -> StreamResume:
        if (self.kind == "cursor") != (self.cursor is not None):
            raise ValueError("resume names a cursor input exactly when its kind is cursor")
        return self


class StreamLimits(ContractModel):
    """The bounds and endings of a streamed input or output. Each message is validated alone."""

    # Largest message in bytes; a larger one fails the call.
    message_bytes: int | None = Field(default=None, gt=0)
    # Most messages one call carries in each streamed direction.
    messages: int | None = Field(default=None, gt=0)
    # A call with no message for this long ends.
    idle: Duration | None = None
    # Messages held for a slow reader before `pressure` applies.
    buffer: int | None = Field(default=None, gt=0)
    # wait: stop reading the writer until the reader catches up. fail: end the call.
    pressure: Literal["wait", "fail"] | None = None
    # allowed: the caller can finish sending while it still receives. refused: it cannot.
    half_close: Literal["allowed", "refused"] | None = None
    # What the caller sees when the call fails after a message was delivered: a typed failure, or
    # a normal end that must be told apart from completion by the caller's own cursor.
    partial: Literal["failure", "end"] | None = None
    resume: StreamResume | None = None
