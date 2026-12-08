"""Closed-contract snapshot parser with capture-local declaration identities."""

from __future__ import annotations

import json
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any

from dryv.author.contracts import AuthorState, DeclarationIdentity
from dryv.author.contracts.registry import SNAPSHOT_CONTRACTS

from dryv.compiler.contracts.diagnostics import ProjectPythonError
from dryv.compiler.contracts.execution import CapturedAuthor
from dryv.compiler.modules.snapshot.validation import validate_contract


def _resolve_type(reference: str) -> type[Any]:
    for contract in SNAPSHOT_CONTRACTS:
        if reference == f"{contract.__module__}:{contract.__qualname__}":
            return contract
    raise ProjectPythonError(f"unsupported author snapshot type {reference!r}")


class _SnapshotDecoder:
    def __init__(self) -> None:
        self.identities: dict[int, DeclarationIdentity] = {}

    def _decode_dataclass(self, cls: type[Any], raw_fields: dict[str, Any]) -> Any:
        dataclass_fields = {item.name: item for item in fields(cls)}
        if set(raw_fields) != set(dataclass_fields):
            raise ProjectPythonError(f"author snapshot fields do not match {cls.__name__}")

        decoded = {name: self._decode(raw_fields[name]) for name in raw_fields}
        instance = cls(
            **{
                name: decoded[name]
                for name, definition in dataclass_fields.items()
                if definition.init
            }
        )
        validate_contract(instance, cls)

        for name, definition in dataclass_fields.items():
            if definition.init:
                continue
            if getattr(instance, name) != decoded[name]:
                raise ProjectPythonError(
                    f"author snapshot derived field {cls.__name__}.{name} does not match its canonical value"
                )
        return instance

    def _decode(self, value: Any) -> Any:
        if isinstance(value, list):
            return [self._decode(item) for item in value]
        if not isinstance(value, dict):
            return value
        if "$tuple" in value:
            items = value["$tuple"]
            if not isinstance(items, list):
                raise ProjectPythonError("invalid tuple in author snapshot")
            return tuple(self._decode(item) for item in items)
        if "$dict" in value:
            entries = value["$dict"]
            if not isinstance(entries, list):
                raise ProjectPythonError("invalid mapping in author snapshot")
            result: dict[Any, Any] = {}
            for pair in entries:
                if not isinstance(pair, list) or len(pair) != 2:
                    raise ProjectPythonError("invalid mapping entry in author snapshot")
                result[self._decode(pair[0])] = self._decode(pair[1])
            return result
        if "$identity" in value:
            number = value["$identity"]
            label = value.get("$label")
            if (
                not isinstance(number, int)
                or isinstance(number, bool)
                or number < 1
                or not isinstance(label, str)
            ):
                raise ProjectPythonError("invalid declaration identity in author snapshot")
            existing = self.identities.get(number)
            if existing is not None and existing.label != label:
                raise ProjectPythonError(
                    "conflicting declaration identity labels in author snapshot"
                )
            return self.identities.setdefault(number, DeclarationIdentity(label))
        if "$enum" in value:
            enum_type = _resolve_type(str(value["$enum"]))
            if not issubclass(enum_type, Enum):
                raise ProjectPythonError("author snapshot enum marker did not resolve to an Enum")
            return enum_type(self._decode(value.get("$value")))
        if "$type" in value:
            cls = _resolve_type(str(value["$type"]))
            if not is_dataclass(cls):
                raise ProjectPythonError("author snapshot type is not a supported dataclass")
            raw_fields = value.get("$fields")
            if not isinstance(raw_fields, dict):
                raise ProjectPythonError("author snapshot dataclass fields are invalid")
            return self._decode_dataclass(cls, raw_fields)
        return {key: self._decode(item) for key, item in value.items()}


def parse_capture_payload(text: str, python_executable: str) -> CapturedAuthor:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProjectPythonError("project authoring bootstrap returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise ProjectPythonError("project authoring bootstrap returned an invalid payload")
    if not isinstance(payload.get("authorVersion"), str) or not isinstance(
        payload.get("authorRepresentation"), str
    ):
        raise ProjectPythonError("project authoring bootstrap returned invalid version metadata")
    state = _SnapshotDecoder()._decode(payload.get("state"))
    if not isinstance(state, AuthorState):
        raise ProjectPythonError("project authoring bootstrap did not return AuthorState")
    return CapturedAuthor(
        state=state,
        author_version=payload["authorVersion"],
        author_representation=payload["authorRepresentation"],
        python_executable=python_executable,
    )
