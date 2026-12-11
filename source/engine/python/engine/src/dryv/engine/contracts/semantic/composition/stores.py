from __future__ import annotations

from typing import Annotated

from pydantic import Field, field_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel
from dryv.engine.contracts.semantic.foundation.refs import StoreRef

from .execution import ExecutionStorage

ExtensionName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]


class Store(ContractModel):
    execution: ExecutionStorage | None = None
    description: str | None = None
    extensions: list[ExtensionName] | None = None
    namespace_descriptions: dict[str, str] = Field(default_factory=dict)

    @field_validator("namespace_descriptions")
    @classmethod
    def validate_namespaces(cls, value: dict[str, str]) -> dict[str, str]:
        import re

        if any(
            not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) or name == "_dryv" for name in value
        ):
            raise ValueError("namespace descriptions require valid, non-reserved namespace names")
        if any("\x00" in text for text in value.values()):
            raise ValueError("PostgreSQL descriptions cannot contain NUL")
        return dict(sorted(value.items()))

    @field_validator("extensions")
    @classmethod
    def sort_extensions(cls, value: list[ExtensionName] | None) -> list[ExtensionName] | None:
        return sorted(set(value)) if value else None


class StoreAccess(ContractModel):
    store: StoreRef
    read: bool = True
    write: bool = False
