from __future__ import annotations

import re
from typing import ClassVar

from pydantic import ConfigDict, RootModel, field_validator

_REFERENCE_KEY_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


class PackReference(RootModel[str]):
    """Typed internal reference owned by a single dryv.pack.yaml document."""

    model_config = ConfigDict(frozen=True, strict=True)
    expected_prefix: ClassVar[str | None] = None

    @field_validator("root")
    @classmethod
    def validate_reference(cls, value: str) -> str:
        if not value.startswith("#/"):
            raise ValueError("pack references must be internal JSON Pointers starting with '#/'")
        prefix = cls.expected_prefix
        if prefix is not None:
            if not value.startswith(prefix):
                raise ValueError(f"reference must target {prefix}")
            key = value[len(prefix) :]
            if _REFERENCE_KEY_PATTERN.fullmatch(key) is None:
                raise ValueError("pack reference must target one valid registry key")
        return value

    @property
    def key(self) -> str:
        prefix = self.expected_prefix
        if prefix is None or not self.root.startswith(prefix):
            raise ValueError("reference kind does not define a registry prefix")
        return self.root[len(prefix) :]


class SelectionRef(PackReference):
    expected_prefix = "#/selections/"


class TemplateRef(PackReference):
    expected_prefix = "#/templates/"


_SLOT_KEY_PATTERN = re.compile(r"^[a-z]+(\.[a-z]+)+$")


class NeedRef(RootModel[str]):
    """Reference to a slot the pack needs: ``#/needs/<slot>``."""

    model_config = ConfigDict(frozen=True, strict=True)

    @field_validator("root")
    @classmethod
    def validate_reference(cls, value: str) -> str:
        prefix = "#/needs/"
        if not value.startswith(prefix) or not _SLOT_KEY_PATTERN.fullmatch(value[len(prefix) :]):
            raise ValueError("need references must look like '#/needs/<slot>'")
        return value

    @property
    def slot(self) -> str:
        return self.root.removeprefix("#/needs/")
