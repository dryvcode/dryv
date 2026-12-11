from __future__ import annotations

from typing import Annotated, Literal, TypeAlias

from pydantic import Field, RootModel

from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NameContext,
    SemanticLinkContext,
)
from dryv.engine.contracts.generation.context.constraints import LengthContext
from dryv.engine.contracts.semantic.common import CanonicalValue


class PrimitiveTypeContext(ContextModel):
    kind: Literal["primitive"]
    name: Literal["string", "number", "boolean"]


class ReferenceTypeContext(ContextModel):
    kind: Literal["reference"]
    target: SemanticLinkContext


class LiteralTypeContext(ContextModel):
    kind: Literal["literal"]
    value: CanonicalValue


class ArrayTypeContext(ContextModel):
    kind: Literal["array"]
    items: TypeContext
    length: LengthContext | None


class TupleTypeContext(ContextModel):
    kind: Literal["tuple"]
    items: list[TypeContext]


class RecordTypeContext(ContextModel):
    kind: Literal["record"]
    keys: TypeContext
    values: TypeContext


class ObjectTypeFieldContext(ContextModel):
    name: NameContext
    type: TypeContext
    required: bool


class ObjectTypeContext(ContextModel):
    kind: Literal["object"]
    fields: list[ObjectTypeFieldContext]


class UnionTypeContext(ContextModel):
    kind: Literal["union"]
    members: list[TypeContext]


class ParameterTypeContext(ContextModel):
    kind: Literal["parameter"]
    name: NameContext


class GenericTypeContext(ContextModel):
    kind: Literal["generic"]
    target: SemanticLinkContext
    arguments: list[TypeContext]


class NullableTypeContext(ContextModel):
    kind: Literal["nullable"]
    value: TypeContext


TypeContextNode: TypeAlias = Annotated[
    PrimitiveTypeContext
    | ReferenceTypeContext
    | LiteralTypeContext
    | ArrayTypeContext
    | TupleTypeContext
    | RecordTypeContext
    | ObjectTypeContext
    | UnionTypeContext
    | ParameterTypeContext
    | GenericTypeContext
    | NullableTypeContext,
    Field(discriminator="kind"),
]


class TypeContext(RootModel[TypeContextNode]):
    """Renderer-neutral recursive type tree."""


TypeContext.model_rebuild()
for _model in (
    ArrayTypeContext,
    TupleTypeContext,
    RecordTypeContext,
    ObjectTypeFieldContext,
    ObjectTypeContext,
    UnionTypeContext,
    GenericTypeContext,
    NullableTypeContext,
):
    _model.model_rebuild()
