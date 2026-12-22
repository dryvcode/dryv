"""Typed read parameter bindings, distinct from field and expression-context bindings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TypeVar

from dryv.author.contracts import DeclRef, OperationPortRefState, PolicyProvidedValueState
from dryv.author.modules.behavior.handles import PolicyValue, ReadHandle
from dryv.author.modules.behavior.operations import InputField
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.persistence.query import Parameter, ParameterInfo, parameters

T = TypeVar("T")


@dataclass(frozen=True, init=False)
class ParameterBinding:
    _parameter: ParameterInfo
    _source: OperationPortRefState | PolicyProvidedValueState

    def __init__(self) -> None:
        raise TypeError("Construct parameter bindings through bind(parameter, source)")

    @classmethod
    def _of(
        cls, parameter: ParameterInfo, source: OperationPortRefState | PolicyProvidedValueState
    ) -> ParameterBinding:
        result = object.__new__(cls)
        object.__setattr__(result, "_parameter", parameter)
        object.__setattr__(result, "_source", source)
        return result


def bind_parameter(
    target: Parameter[T], source: InputField[T] | PolicyValue[T]
) -> ParameterBinding:
    if isinstance(source, InputField):
        value: OperationPortRefState | PolicyProvidedValueState = source.port
    else:
        value = PolicyProvidedValueState(policy=source.policy.ref.ref(), name=source.slot.name)
    return ParameterBinding._of(target, value)


def binding_row(row: tuple[Any, ...] | list[Any]) -> ParameterBinding:
    """One `binds` entry: `(parameter, ACCOUNT)` for a named policy value, or the long form
    `(parameter, policy, slot)`. The source is a verified policy slot, never a caller field."""
    if len(row) == 2:
        parameter, value = row
        if not isinstance(value, PolicyValue):
            raise AuthoringError(
                "binds takes (parameter, Policy.field(slot)) or (parameter, policy, slot)"
            )
    elif len(row) == 3:
        parameter, policy, slot = row
        if not hasattr(policy, "field"):
            raise AuthoringError("binds names a policy and one of its slots")
        value = policy.field(slot)
    else:
        raise AuthoringError("binds takes (parameter, policy value) or (parameter, policy, slot)")
    if not isinstance(parameter, Parameter):
        raise AuthoringError("binds starts with a read parameter")
    return bind_parameter(parameter, value)


def query_parameters(
    query: ReadHandle, bindings: tuple[ParameterBinding, ...], owner: DeclRef
) -> dict[str, OperationPortRefState | PolicyProvidedValueState]:
    if query._declaration is not None:
        declared = query._declaration.all_parameters()
    else:
        declared = {} if query.parameters is None else parameters(query.parameters)
    found: dict[str, OperationPortRefState | PolicyProvidedValueState] = {}
    for binding in bindings:
        target, source = binding._parameter, binding._source
        if target.owner is None or declared.get(target.name) is not target:
            raise AuthoringError("Parameter binding belongs to a different read")
        if target.name in found:
            raise AuthoringError("Duplicate read parameter binding")
        if isinstance(source, OperationPortRefState) and source.operation != owner:
            raise AuthoringError("Read input binding belongs to a different operation")
        found[target.name] = source
    required = {name for name, parameter in declared.items() if not parameter.optional}
    if not required <= found.keys():
        raise AuthoringError(
            f"Missing read parameter bindings: {', '.join(sorted(required - found.keys()))}"
        )
    return found
