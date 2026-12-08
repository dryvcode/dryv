from __future__ import annotations

from collections.abc import Iterator, Mapping
from copy import deepcopy
from typing import Literal, Self

from pydantic import Field, ModelWrapValidatorHandler, PrivateAttr, ValidationError, model_validator

from dryv.engine.contracts.generation.actions import ActionSet
from dryv.engine.contracts.generation.usage import (
    AuthoringActivation,
    BuildSettings,
    DestinationSet,
    PackActivation,
    UsageSources,
)
from dryv.engine.contracts.generation.usage.document import DryvUsage
from dryv.engine.contracts.semantic.common import ContractModel


class ExampleMaterializationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _escape_pointer_segment(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def _pointer(path: tuple[str, ...]) -> str:
    return "#/" + "/".join(_escape_pointer_segment(segment) for segment in path)


def _read_options(value: Mapping[str, object], path: tuple[str, ...]) -> dict[str, list[object]]:
    raw = value.get("$options")
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ExampleMaterializationError(
            "example.options.invalid",
            f"{_pointer(path) if path else '#'}.$options must be an object",
        )

    result: dict[str, list[object]] = {}
    for field, choices in raw.items():
        if not isinstance(field, str) or not field or field == "$options":
            raise ExampleMaterializationError(
                "example.options.field_invalid",
                f"{_pointer(path) if path else '#'}.$options contains an invalid field name",
            )
        if not isinstance(choices, list) or not choices:
            raise ExampleMaterializationError(
                "example.options.empty",
                f"{_pointer((*path, field))} options must be a non-empty list",
            )
        result[field] = choices
    return result


def _resolve_value(
    value: object,
    path: tuple[str, ...],
    selections: Mapping[str, int],
    encountered: set[str],
    option_sets: dict[str, tuple[object, ...]],
) -> object:
    if isinstance(value, list):
        return [
            _resolve_value(item, (*path, str(index)), selections, encountered, option_sets)
            for index, item in enumerate(value)
        ]
    if not isinstance(value, Mapping):
        return deepcopy(value)

    options = _read_options(value, path)
    targeted = set(options)
    result: dict[str, object] = {}

    for field, item in value.items():
        if field == "$options" or field in targeted:
            continue
        if not isinstance(field, str):
            raise ExampleMaterializationError(
                "example.options.field_invalid",
                f"{_pointer(path) if path else '#'} contains a non-string field",
            )
        result[field] = _resolve_value(
            item,
            (*path, field),
            selections,
            encountered,
            option_sets,
        )

    for field, alternatives in options.items():
        choices = ([value[field]] if field in value else []) + alternatives
        pointer = _pointer((*path, field))
        encountered.add(pointer)
        option_sets[pointer] = tuple(deepcopy(choice) for choice in choices)

        index = selections.get(pointer, 0)
        if type(index) is not int or index < 0 or index >= len(choices):
            raise ExampleMaterializationError(
                "example.options.selection_invalid",
                f"{pointer} selection must be an index from 0 to {len(choices) - 1}",
            )
        result[field] = _resolve_value(
            choices[index],
            (*path, field),
            selections,
            encountered,
            option_sets,
        )

    return result


def _materialize_document(
    raw: Mapping[str, object],
    selections: Mapping[str, int] | None = None,
) -> tuple[dict[str, object], dict[str, tuple[object, ...]]]:
    selected = selections or {}
    encountered: set[str] = set()
    option_sets: dict[str, tuple[object, ...]] = {}
    resolved = _resolve_value(raw, (), selected, encountered, option_sets)
    if not isinstance(resolved, dict):
        raise ExampleMaterializationError(
            "example.root.invalid",
            "dryv.example document root must be an object",
        )

    unknown = sorted(set(selected) - encountered)
    if unknown:
        raise ExampleMaterializationError(
            "example.options.selection_unknown",
            f"unknown option selection {unknown[0]!r}",
        )
    return resolved, option_sets


def _selection_cases(
    value: object,
    path: tuple[str, ...] = (),
    inherited: Mapping[str, int] | None = None,
) -> Iterator[dict[str, int]]:
    base = dict(inherited or {})
    if isinstance(value, list):
        for index, item in enumerate(value):
            yield from _selection_cases(item, (*path, str(index)), base)
        return
    if not isinstance(value, Mapping):
        return

    options = _read_options(value, path)
    targeted = set(options)

    for field, item in value.items():
        if field == "$options" or field in targeted or not isinstance(field, str):
            continue
        yield from _selection_cases(item, (*path, field), base)

    for field, alternatives in options.items():
        choices = ([value[field]] if field in value else []) + alternatives
        pointer = _pointer((*path, field))
        for index, choice in enumerate(choices):
            selected = {**base, pointer: index}
            if index != 0:
                yield selected
            yield from _selection_cases(choice, (*path, field), selected)


class DryvExample(ContractModel):
    """Usage-shaped setup guidance with generic ordered field alternatives."""

    version: Literal["dryv.example/v1alpha1"]
    sources: UsageSources
    actions: ActionSet = Field(default_factory=ActionSet)
    destinations: DestinationSet
    authoring: AuthoringActivation
    packs: dict[str, PackActivation] = Field(default_factory=dict)
    build: BuildSettings = Field(default_factory=BuildSettings)

    _raw_document: dict[str, object] = PrivateAttr(default_factory=dict)

    @model_validator(mode="wrap")
    @classmethod
    def materialize_and_validate_options(
        cls,
        value: object,
        handler: ModelWrapValidatorHandler[Self],
    ) -> Self:
        if not isinstance(value, Mapping):
            return handler(value)

        raw = deepcopy(dict(value))
        resolved, _ = _materialize_document(raw)
        model = handler(resolved)
        model._raw_document = raw

        # The default result must be ordinary valid Usage.
        model.materialize_usage()

        # Every listed alternative must also materialize to ordinary valid Usage
        # when all unrelated fields use their defaults.
        seen: set[tuple[tuple[str, int], ...]] = set()
        for selections in _selection_cases(raw):
            marker = tuple(sorted(selections.items()))
            if marker in seen:
                continue
            seen.add(marker)
            try:
                model.materialize_usage(selections)
            except (ValidationError, ExampleMaterializationError, ValueError) as exc:
                selected = ", ".join(f"{path}={index}" for path, index in marker)
                raise ValueError(f"invalid example option ({selected}): {exc}") from exc
        return model

    def available_options(
        self,
        selections: Mapping[str, int] | None = None,
    ) -> dict[str, tuple[object, ...]]:
        """Return ordered effective choices visible for the selected example branch.

        When a normal field value is authored beside $options, it is choice 0.
        When the field is absent, the first item in $options is choice 0.
        """

        _, option_sets = _materialize_document(self._raw_document, selections)
        return option_sets

    def materialize_usage(
        self,
        selections: Mapping[str, int] | None = None,
    ) -> DryvUsage:
        """Resolve $options and validate the result as ordinary concrete Usage."""

        payload, _ = _materialize_document(self._raw_document, selections)
        payload["version"] = "dryv/v1alpha1"
        return DryvUsage.model_validate(payload)

    def resolved_actions(self, destination_name: str) -> tuple[tuple[str, str], ...]:
        return self.materialize_usage().resolved_actions(destination_name)
