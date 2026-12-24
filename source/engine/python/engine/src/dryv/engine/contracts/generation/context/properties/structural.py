from __future__ import annotations

from typing import Literal

from pydantic import model_validator

from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NameContext,
    SemanticLinkContext,
)
from dryv.engine.contracts.generation.context.properties.base import PropertyContextBase
from dryv.engine.contracts.generation.context.types import TypeContext


class UnionMemberContext(ContextModel):
    name: NameContext
    type: TypeContext


class UnionPropertyContext(PropertyContextBase):
    discriminant: NameContext
    representation: Literal["adjacent", "internal"]
    members: list[UnionMemberContext]


class RecordPropertyContext(PropertyContextBase):
    keys: TypeContext
    values: TypeContext


class TupleItemContext(ContextModel):
    index: int
    type: TypeContext


class TuplePropertyContext(PropertyContextBase):
    items: list[TupleItemContext]


class GenericParameterContext(ContextModel):
    name: NameContext
    description: str | None


class GenericPropertyContext(PropertyContextBase):
    kind: Literal["definition", "application"]
    parameters: list[GenericParameterContext]
    value: TypeContext | None
    target: SemanticLinkContext | None
    arguments: list[TypeContext]

    @model_validator(mode="after")
    def validate_variant(self) -> GenericPropertyContext:
        if self.kind == "definition":
            if self.value is None or self.target is not None or self.arguments:
                raise ValueError(
                    "generic definition requires value and must not define target/arguments"
                )
            return self
        if self.target is None or self.parameters or self.value is not None:
            raise ValueError(
                "generic application requires target and must not define parameters/value"
            )
        return self
