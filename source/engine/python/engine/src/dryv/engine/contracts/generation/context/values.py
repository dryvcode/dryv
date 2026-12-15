from __future__ import annotations

from typing import TYPE_CHECKING, Literal, TypeAlias

from pydantic import Field, model_validator

from dryv.engine.contracts.generation.context.classification import (
    SemanticValueClassificationContext,
)
from dryv.engine.contracts.generation.context.common import (
    ContextModel,
    NameContext,
    SemanticLinkContext,
)
from dryv.engine.contracts.generation.context.constraints import ArrayBoundsContext
from dryv.engine.contracts.generation.context.metadata.file import GeneratedRepresentationsContext
from dryv.engine.contracts.semantic.definitions.schemas import GeometryDimensions, GeometryShape

if TYPE_CHECKING:
    from dryv.engine.contracts.generation.context.properties import (
        CompositePropertyContext,
        EnumPropertyContext,
        GenericPropertyContext,
        LiteralPropertyContext,
        PrimitivePropertyContext,
        RecordPropertyContext,
        TemporalPropertyContext,
        TuplePropertyContext,
        UnionPropertyContext,
    )
    from dryv.engine.contracts.generation.context.schemas import SchemaContext

PropertyValueKind: TypeAlias = Literal[
    "primitive",
    "enum",
    "composite",
    "literal",
    "union",
    "record",
    "tuple",
    "generic",
    "temporal",
]
SemanticValueKind: TypeAlias = Literal["property", "schema", "unknown", "dynamic", "geometry"]


class GeometryContext(ContextModel):
    shape: GeometryShape
    srid: int
    dimensions: GeometryDimensions
    geography: bool


class PropertySemanticValueContext(ContextModel):
    kind: PropertyValueKind
    primitive: PrimitivePropertyContext | None
    enum: EnumPropertyContext | None
    composite: CompositePropertyContext | None
    literal: LiteralPropertyContext | None
    union: UnionPropertyContext | None
    record: RecordPropertyContext | None
    tuple: TuplePropertyContext | None
    generic: GenericPropertyContext | None
    temporal: TemporalPropertyContext | None

    @model_validator(mode="after")
    def validate_branch(self) -> PropertySemanticValueContext:
        branches = {
            "primitive": self.primitive,
            "enum": self.enum,
            "composite": self.composite,
            "literal": self.literal,
            "union": self.union,
            "record": self.record,
            "tuple": self.tuple,
            "generic": self.generic,
            "temporal": self.temporal,
        }
        active = [name for name, value in branches.items() if value is not None]
        if active != [self.kind]:
            raise ValueError("exactly the property branch matching kind must be populated")
        return self


class SemanticValueContext(ContextModel):
    kind: SemanticValueKind
    is_: SemanticValueClassificationContext = Field(
        default_factory=SemanticValueClassificationContext,
        validation_alias="is",
        serialization_alias="is",
    )
    property: PropertySemanticValueContext | None
    geometry: GeometryContext | None = None
    schema_: SchemaContext | None = Field(validation_alias="schema", serialization_alias="schema")
    generated: GeneratedRepresentationsContext = Field(
        default_factory=lambda: GeneratedRepresentationsContext(
            all=[],
            same_pack=[],
            schema_types=None,
            schema_validation=None,
            schema_persistence=None,
            schema_examples=None,
            property_enum_types=None,
            property_types=None,
            operation_client=None,
            operation_server=None,
            operation_implementation=None,
            operation_usecase=None,
            module_provider=None,
        )
    )

    @model_validator(mode="after")
    def validate_branch(self) -> SemanticValueContext:
        if (self.kind == "geometry") != (self.geometry is not None):
            raise ValueError("geometry semantic values require the geometry branch exclusively")
        if self.kind == "property":
            if self.property is None or self.schema_ is not None:
                raise ValueError("property semantic values require only the property branch")
        elif self.kind == "schema":
            if self.schema_ is None or self.property is not None:
                raise ValueError("schema semantic values require only the schema branch")
        elif self.property is not None or self.schema_ is not None:
            raise ValueError("unknown/dynamic semantic values do not carry a nested branch")
        return self


class ValuePortContext(ContextModel):
    index: int
    name: NameContext
    value: SemanticValueContext


class InputFieldContext(ContextModel):
    """One named value an Operation receives."""

    name: NameContext
    # Null for a schema field without a value reference (unknown or dynamic fields).
    value: SemanticValueContext | None
    optional: bool
    nullable: bool
    sensitive: bool
    stream: bool
    array: ArrayBoundsContext | None


class OperationInputContext(ContextModel):
    """An Operation's single input. `fields` is always named: a schema input lists the
    schema's fields, and `value` is the schema itself."""

    kind: Literal["fields", "schema"]
    value: SemanticValueContext | None
    fields: list[InputFieldContext]
    unknown_properties: Literal["reject", "strip", "keep"] | None


class OperationOutputContext(ContextModel):
    value: SemanticValueContext
    array: ArrayBoundsContext | None
    stream: bool


class OperationPortLinkContext(ContextModel):
    operation: SemanticLinkContext
    direction: Literal["input", "output"]
    # The input field's name; null for the output or a whole schema input.
    field: NameContext | None
    # Nested schema field names below that value; empty when the port itself is meant.
    path: list[NameContext]
    # The last nested name, else the field's name, else "input" / "output".
    name: NameContext
    value: SemanticValueContext


class WorkflowPortLinkContext(ContextModel):
    workflow: SemanticLinkContext
    direction: Literal["input", "output"]
    index: int
    name: NameContext
    value: SemanticValueContext


class WorkflowStepLinkContext(ContextModel):
    workflow: SemanticLinkContext
    name: NameContext
