"""Author-only element metadata; existing field cardinality remains canonical."""

from dataclasses import dataclass

from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.schema.fields import FieldInfo, ProjectionSchema, Schema


@dataclass(frozen=True)
class ArrayElement:
    minimum: int
    shape: type[Schema] | ProjectionSchema | None

    def check(self, index: int) -> None:
        if type(index) is not int or index < 0 or index >= self.minimum:
            raise AuthoringError("Array index must be guaranteed by canonical minimum length")


def array_element(field: FieldInfo) -> ArrayElement | None:
    state = field.spec.to_state()
    if state.optional or state.nullable or state.array is None or state.array.min is None:
        return None
    shape = field._shape
    return ArrayElement(
        state.array.min,
        shape
        if isinstance(shape, (type, ProjectionSchema))
        else None
        if shape is None
        else shape(),
    )


def require_element(value: ArrayElement | None, index: int) -> ArrayElement:
    if value is None:
        raise AuthoringError("Array index must be guaranteed by canonical minimum length")
    value.check(index)
    return value
