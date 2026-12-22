"""Reusable execution settings: immutable values shared by any number of operations.

Each setting validates when it is built and applies to an operation declaration without being
consumed, so one `Retry` or `Limit` can serve several operations and a local setting afterwards
overrides it. A setting never infers safety: retry on a write is still rejected by the Engine
unless the operation is repeatable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dryv.author.contracts import (
    OperationPortRefState,
    PolicyProvidedValueState,
    RetryState,
    StreamLimitsState,
    TrustedKeyState,
)
from dryv.author.modules.behavior.behavior import (
    DurationInput,
    ExecutionSetting,
    OperationDeclaration,
    _duration,
    rate_limit_state,
    retry_state,
    stream_limits_state,
)
from dryv.author.modules.foundation.core import AuthoringError


@dataclass(frozen=True)
class Retry:
    """At most `attempts` tries in total, waiting `backoff` seconds between them.

    `growth="exponential"` doubles each wait (needs three attempts), `ceiling` caps one wait, and
    `deadline` says whether the operation timeout bounds each `"attempt"` or the whole `"call"`.
    """

    attempts: int
    backoff: DurationInput | None = None
    growth: Literal["fixed", "exponential"] | None = None
    ceiling: DurationInput | None = None
    deadline: Literal["attempt", "call"] | None = None

    def __post_init__(self) -> None:
        self.state()

    def state(self) -> RetryState:
        """The contract this value lowers to; scope and application defaults use it too."""
        return retry_state(
            self.attempts,
            self.backoff,
            growth=self.growth,
            ceiling=self.ceiling,
            deadline=self.deadline,
        )

    def apply(self, operation: OperationDeclaration) -> OperationDeclaration:
        return operation.retry(
            max_attempts=self.attempts,
            backoff=self.backoff,
            growth=self.growth,
            ceiling=self.ceiling,
            deadline=self.deadline,
        )


@dataclass(frozen=True)
class Timeout:
    """The deadline for one invocation."""

    duration: DurationInput

    def __post_init__(self) -> None:
        _duration(self.duration, "timeout")

    def apply(self, operation: OperationDeclaration) -> OperationDeclaration:
        return operation.timeout(self.duration)


@dataclass(frozen=True)
class Cache:
    """Keep a result for `duration`. Private unless `shared` is set explicitly."""

    duration: DurationInput
    shared: bool = False

    def __post_init__(self) -> None:
        _duration(self.duration, "cache duration")
        if not isinstance(self.shared, bool):
            raise AuthoringError("cache sharing requires a boolean")

    def apply(self, operation: OperationDeclaration) -> OperationDeclaration:
        return operation.cache(ttl=self.duration, shared=self.shared)


@dataclass(frozen=True)
class Limit:
    """Accept at most `requests` calls per `within` window and key. The key is never inferred."""

    requests: int
    within: DurationInput
    key: TrustedKeyState | OperationPortRefState

    def __post_init__(self) -> None:
        rate_limit_state(self.requests, self.within, self.key)

    def apply(self, operation: OperationDeclaration) -> OperationDeclaration:
        return operation.rate_limit(limit=self.requests, window=self.within, key=self.key)


@dataclass(frozen=True)
class Once:
    """Recover the earlier result for a repeated key; reject a changed request under that key."""

    key: int | Literal["client"]
    boundary: PolicyProvidedValueState | Literal["caller"]
    retention: DurationInput

    def __post_init__(self) -> None:
        _duration(self.retention, "replay retention")
        if isinstance(self.key, bool) or not (
            self.key == "client" or (isinstance(self.key, int) and self.key >= 0)
        ):
            raise AuthoringError("a replay key is an input index or 'client'")

    def apply(self, operation: OperationDeclaration) -> OperationDeclaration:
        return operation.idempotent_by(self.key, boundary=self.boundary, retention=self.retention)


@dataclass(frozen=True)
class Expiry:
    """How long an approval decision stays valid. The operation must confirm its inputs."""

    duration: DurationInput

    def __post_init__(self) -> None:
        _duration(self.duration, "approval expiry")

    def apply(self, operation: OperationDeclaration) -> OperationDeclaration:
        return operation.expiry(self.duration)


@dataclass(frozen=True)
class StreamLimits:
    """Bounds and endings of a stream. Every field is optional; none is inferred.

    `resume` is `"reopen"` or `("cursor", input_name)`.
    """

    message_bytes: int | None = None
    messages: int | None = None
    idle: DurationInput | None = None
    buffer: int | None = None
    pressure: Literal["wait", "fail"] | None = None
    half_close: Literal["allowed", "refused"] | None = None
    partial: Literal["failure", "end"] | None = None
    resume: Literal["reopen"] | tuple[Literal["cursor"], str] | None = None

    def __post_init__(self) -> None:
        self.state()

    def state(self) -> StreamLimitsState:
        return stream_limits_state(
            message_bytes=self.message_bytes,
            messages=self.messages,
            idle=self.idle,
            buffer=self.buffer,
            pressure=self.pressure,
            half_close=self.half_close,
            partial=self.partial,
            resume=self.resume,
        )

    def apply(self, operation: OperationDeclaration) -> OperationDeclaration:
        return operation.stream_limits(
            message_bytes=self.message_bytes,
            messages=self.messages,
            idle=self.idle,
            buffer=self.buffer,
            pressure=self.pressure,
            half_close=self.half_close,
            partial=self.partial,
            resume=self.resume,
        )


@dataclass(frozen=True)
class Cost:
    """A planning hint (`"cheap"` or `"costly"`); never relaxes bounds, paging or access."""

    hint: Literal["cheap", "costly"]

    def __post_init__(self) -> None:
        if self.hint not in ("cheap", "costly"):
            raise AuthoringError("cost is 'cheap' or 'costly'")

    def apply(self, operation: OperationDeclaration) -> OperationDeclaration:
        return operation.cost(self.hint)


def apply_settings(
    operation: OperationDeclaration, *settings: ExecutionSetting
) -> OperationDeclaration:
    """Apply shared settings in order; a later retry, timeout, cache or replay replaces an earlier one."""
    for setting in settings:
        setting.apply(operation)
    return operation
