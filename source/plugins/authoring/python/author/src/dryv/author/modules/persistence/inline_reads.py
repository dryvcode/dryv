"""A read written inside a class operation: its parameters bind to input fields of the same name."""

from __future__ import annotations

from typing import Any, cast

from dryv.author.modules.behavior.handles import ReadHandle
from dryv.author.modules.behavior.operations import InputPort, Operation
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.persistence.bindings import ParameterBinding, bind_parameter
from dryv.author.modules.persistence.paging import PageStyle, apply_paging
from dryv.author.modules.persistence.query import Parameter, parameters
from dryv.author.modules.persistence.reads import Read


def read_of(words: object) -> tuple[ReadHandle, Read]:
    """The registered read a `reads` word names, bare or in a one-item list, and its declaration."""
    items = tuple(words) if isinstance(words, (list, tuple)) else (words,)
    if len(items) == 1 and isinstance(items[0], Read):
        raise AuthoringError(
            "reads names a registered read: write `Rows = group.read(name, Read(...))` first, "
            "so the result schema can be written with query=Rows"
        )
    if len(items) != 1 or not isinstance(items[0], ReadHandle):
        raise AuthoringError("reads takes one registered read, bare or in a one-item list")
    declaration = items[0]._declaration
    if declaration is None:
        raise AuthoringError("reads takes a read registered by this author")
    return items[0], declaration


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
