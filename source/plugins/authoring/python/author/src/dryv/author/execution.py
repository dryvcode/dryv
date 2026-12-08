from __future__ import annotations

from collections.abc import Mapping

from .core import Ref, as_decl_ref
from .state import CanonicalValue, ExecutionValueState


def event_input(*path: str) -> ExecutionValueState:
    return ExecutionValueState(kind="input", path=path)


def event_output(*path: str) -> ExecutionValueState:
    return ExecutionValueState(kind="output", path=path)


def event_policy(policy: Ref, name: str, *path: str) -> ExecutionValueState:
    return ExecutionValueState(
        kind="policy",
        policy=as_decl_ref(policy, frozenset({"policy"}), "event policy"),
        name=name,
        path=path,
    )


def event_literal(value: CanonicalValue) -> ExecutionValueState:
    return ExecutionValueState(kind="literal", value=value)


def event_object(fields: Mapping[str, ExecutionValueState]) -> ExecutionValueState:
    return ExecutionValueState(kind="object", fields=dict(fields))
