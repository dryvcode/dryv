"""Resolve explicit read-result member handles into existing canonical selection paths."""

from collections.abc import Callable
from dataclasses import replace

from dryv.author.contracts import QueryResultSourceState, SchemaState
from dryv.author.modules.behavior.handles import ReadHandle
from dryv.author.modules.foundation.core import AuthoringError, Ref, as_decl_ref
from dryv.author.modules.persistence.reads import (
    Column,
    Computed,
    Member,
    ObjectComputed,
    Related,
    Shape,
)
from dryv.author.modules.schema.fields import Field, FieldInfo, ProjectionSchema, Schema
from dryv.author.modules.schema.schemas import SchemaDeclaration


def structure(field: FieldInfo) -> type[Schema] | ProjectionSchema | None:
    shape = field._shape
    if shape is not None:
        return shape if isinstance(shape, (type, ProjectionSchema)) else shape()
    state = field.spec.to_state()
    # Generic applications may resolve to objects without inferred Python fields.
    return Schema if state.ref is not None and state.ref.kind == "generic" else None


def query_selection_path(
    query: ReadHandle, path: tuple[Member | FieldInfo, ...]
) -> tuple[str, ...]:
    if not path:
        return ()
    read = query._declaration
    if read is None:
        raise AuthoringError("Schema selection requires an authored read declaration")
    current: type[Shape] | type[Schema] | ProjectionSchema | None = read._result_shape
    names: list[str] = []
    for index, item in enumerate(path):
        if isinstance(current, ProjectionSchema):
            raise AuthoringError("Opaque query projection values do not expose inferred fields")
        if isinstance(item, Member):
            if item.owner is not current:
                raise AuthoringError("Query result member belongs to a different read shape")
            if isinstance(item, Related):
                current = item.target
            elif isinstance(item, Column):
                current = structure(item.field)
            elif isinstance(item, ObjectComputed):
                current = item.output
            elif isinstance(item, Computed):
                current = item.output._shape
                if current is None and item.output.ref.kind == "generic":
                    current = Schema
            else:
                current = None
        elif isinstance(item, Field):
            if index == 0 and read._result_shape is None:
                if not any(
                    value.owner is item.owner and value.name == item.name
                    for value in read._result_fields
                ):
                    raise AuthoringError("Query result field is not selected by this read")
            elif current is None or item.owner not in current.__mro__:
                raise AuthoringError("Query result field belongs to a different structured value")
            current = structure(item)
        else:
            raise AuthoringError("Query result selections require typed members or fields")
        names.append(item.name)
        if current is None:
            raise AuthoringError("Query result schema selection must end at structured data")
    return tuple(names)


class QueryResultSchema(SchemaDeclaration):
    """Resolve typed result selectors during fresh lowering, never during registration."""

    def __init__(self, query: Ref, selection: Callable[[], tuple[str, ...]]) -> None:
        super().__init__({})
        self._query_reference = as_decl_ref(query, frozenset({"query"}), "schema query")
        self._selection = selection

    def to_state(self) -> SchemaState:
        return replace(
            super().to_state(),
            from_query=QueryResultSourceState(
                self._query_reference,
                self._selection(),
            ),
        )
