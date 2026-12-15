"""Validate closed authored contract field types at the snapshot parsing boundary."""

from __future__ import annotations

from collections.abc import Mapping
from types import UnionType
from typing import ForwardRef, Literal, Union, cast, get_args, get_origin, get_type_hints

from dryv.author.contracts.registry import SNAPSHOT_CONTRACTS

from dryv.compiler.contracts.diagnostics import ProjectPythonError


def _canonical(value: object) -> bool:
    if value is None or isinstance(value, (str, bool, int, float)):
        return True
    if isinstance(value, list):
        return all(_canonical(item) for item in cast(list[object], value))
    if isinstance(value, dict):
        return all(
            isinstance(key, str) and _canonical(item)
            for key, item in cast(dict[object, object], value).items()
        )
    return False


def _matches(value: object, annotation: object) -> bool:
    if isinstance(annotation, ForwardRef):
        if annotation.__forward_arg__ == "CanonicalValue":
            return _canonical(value)
        raise ProjectPythonError("unsupported forward annotation in snapshot contract")
    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if origin in (Union, UnionType):
        return any(_matches(value, member) for member in arguments)
    if origin is Literal:
        return any(type(value) is type(member) and value == member for member in arguments)
    if origin is tuple:
        if not isinstance(value, tuple):
            return False
        items = cast(tuple[object, ...], value)
        if len(arguments) == 2 and arguments[1] is Ellipsis:
            return all(_matches(item, arguments[0]) for item in items)
        return len(items) == len(arguments) and all(
            _matches(item, member) for item, member in zip(items, arguments, strict=True)
        )
    if origin is list:
        return isinstance(value, list) and all(
            _matches(item, arguments[0]) for item in cast(list[object], value)
        )
    if origin in (dict, Mapping):
        return isinstance(value, dict) and all(
            _matches(key, arguments[0]) and _matches(item, arguments[1])
            for key, item in cast(dict[object, object], value).items()
        )
    if annotation is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if annotation is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(annotation, type):
        return isinstance(value, annotation)
    raise ProjectPythonError("unsupported authored contract annotation")


# Mutually dependent contracts use forward references. Only registered types may resolve them.
_CONTRACT_NAMES = {item.__name__: item for item in SNAPSHOT_CONTRACTS}
_ANNOTATIONS: dict[type[object], tuple[tuple[str, object], ...]] = {}


def _annotations(contract: type[object]) -> tuple[tuple[str, object], ...]:
    cached = _ANNOTATIONS.get(contract)
    if cached is None:
        cached = tuple(get_type_hints(contract, localns=_CONTRACT_NAMES).items())
        _ANNOTATIONS[contract] = cached
    return cached


def validate_contract(value: object, contract: type[object]) -> None:
    for name, annotation in _annotations(contract):
        if not _matches(getattr(value, name), annotation):
            raise ProjectPythonError(f"invalid authored snapshot field {contract.__name__}.{name}")
