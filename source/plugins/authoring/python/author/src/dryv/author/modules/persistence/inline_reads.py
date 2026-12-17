"""A read written inside a class operation: its parameters bind to input fields of the same name."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from dryv.author.modules.behavior.handles import ReadHandle
from dryv.author.modules.behavior.operations import InputPort, Operation, OutputPort
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.persistence.bindings import ParameterBinding, bind_parameter
from dryv.author.modules.persistence.paging import PageStyle, apply_paging
from dryv.author.modules.persistence.query import Parameter, parameters
from dryv.author.modules.persistence.reads import Read
from dryv.author.modules.schema.fields import ProjectionSchema, Schema


def read_of(
    words: object,
    operation: Operation[Any, Any],
    style: PageStyle | None,
    register: Callable[[Read], ReadHandle],
) -> tuple[ReadHandle, Read]:
    """The read a `reads` word names, bare or in a one-item list.

    A registered read is used as it is. A bare `Read(...)` is registered under the operation's
    name; when it selects nothing it returns the projection of its schema that the operation's
    rows are.
    """
    items = tuple(words) if isinstance(words, (list, tuple)) else (words,)
    if len(items) != 1:
        raise AuthoringError("An operation has one read; reads takes one Read or registered read")
    item = items[0]
    if isinstance(item, Read):
        if not item.selects:
            item.select_projection(_rows_schema(operation, style))
        return register(item), item
    if not isinstance(item, ReadHandle) or item._declaration is None:
        raise AuthoringError("reads takes a Read(...) or a read registered by this author")
    return item, item._declaration


def _rows_schema(operation: Operation[Any, Any], style: PageStyle | None) -> type[Schema]:
    """The schema of the rows an operation returns: its page items, its list or its result."""
    if style is not None:
        shape = style.items._shape
        found = shape if isinstance(shape, (type, ProjectionSchema)) or shape is None else shape()
    else:
        out = operation.output
        value = out.schema if isinstance(out, OutputPort) else getattr(out, "value", None)
        found = value if isinstance(value, type) else None
    if not (isinstance(found, type) and issubclass(found, Schema)):
        raise AuthoringError(
            "a read with no select needs an output of projection rows: write the projection "
            "as the output, its list, or the items of the page"
        )
    return found


def bindings_by_name(operation: Operation[Any, Any], read: Read) -> tuple[ParameterBinding, ...]:
    """Bind each parameter of the read to the input field of the same name."""
    declared = {} if read.parameters is None else parameters(read.parameters)
    port = operation.input
    inputs = port.named() if isinstance(port, InputPort) else {}
    found: list[ParameterBinding] = []
    for name, parameter in declared.items():
        source = inputs.get(name)
        if source is None:
            if parameter.optional:
                continue
            raise AuthoringError(
                f"read parameter {name!r} has no input field of the same name on the operation"
            )
        state = source.field.spec.to_state()
        if state.ref != parameter.reference().ref():
            raise AuthoringError(
                f"read parameter {name!r} and the input field of the same name have different types"
            )
        if state.optional and not parameter.optional:
            raise AuthoringError(
                f"input field {name!r} is optional but the read parameter {name!r} is required"
            )
        found.append(bind_parameter(cast("Parameter[Any]", parameter), source))
    return tuple(found)


def bind_inline_read(
    operation: Operation[Any, Any], handle: ReadHandle, read: Read, style: PageStyle | None
) -> None:
    """Page the read with the style and attach it to the operation, parameters bound by name."""
    envelope = None if style is None else apply_paging(style, read)
    operation.query(handle, *bindings_by_name(operation, read), envelope=envelope)
