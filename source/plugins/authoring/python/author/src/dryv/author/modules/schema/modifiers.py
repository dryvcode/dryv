"""Authored projection usage configuration; serialized state stays in the adapter."""

from dataclasses import dataclass

from dryv.author.contracts import FieldArrayState
from dryv.author.contracts.diagnostics import AuthoringError


@dataclass(frozen=True, kw_only=True)
class Array:
    exact: int | None = None
    min: int | None = None
    max: int | None = None

    def __post_init__(self) -> None:
        if any(
            value is not None and (type(value) is not int or value < 0)
            for value in (self.exact, self.min, self.max)
        ):
            raise AuthoringError("Array bounds require nonnegative integers")
        if self.exact is not None and (self.min is not None or self.max is not None):
            raise AuthoringError("Use an exact array length or min/max bounds")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise AuthoringError("Array minimum cannot exceed maximum")


def array_state(value: Array) -> FieldArrayState:
    if not isinstance(value, Array):
        raise AuthoringError("Projection arrays require authored Array configuration")
    return FieldArrayState(
        min=value.exact if value.exact is not None else value.min,
        max=value.exact if value.exact is not None else value.max,
    )
