"""The capability slot catalogue: what one pack can produce for another (decision 0014)."""

from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field

from dryv.engine.contracts.semantic.common import ContractModel

from .refs import TemplateRef
from .selection import SelectionSubject

SlotName: TypeAlias = Literal[
    "schema.types",
    "schema.entity.types",
    "schema.validation",
    "schema.persistence",
    "schema.examples",
    "property.enum.types",
    "property.types",
    "operation.client",
    "operation.server",
    "operation.implementation",
    "operation.usecase",
    "module.provider",
]

SLOT_SUBJECTS: dict[SlotName, tuple[SelectionSubject, ...]] = {
    "schema.types": ("schema",),
    "schema.entity.types": ("schema",),
    "schema.validation": ("schema",),
    "schema.persistence": ("schema",),
    "schema.examples": ("schema",),
    "property.enum.types": ("property.enum",),
    "property.types": (
        "property.primitive",
        "property.composite",
        "property.literal",
        "property.union",
        "property.record",
        "property.tuple",
        "property.generic",
        "property.temporal",
    ),
    "operation.client": ("operation",),
    "operation.server": ("operation",),
    "operation.implementation": ("operation",),
    "operation.usecase": ("operation",),
    "module.provider": ("operation",),
}
"""The subjects each slot covers. A provider exports one symbol per covered subject.

A slot that covers several subjects is provided by one template per subject."""


class SlotProvision(ContractModel):
    """The template whose files fill a slot for other packs."""

    template: TemplateRef = Field(validation_alias="$ref", serialization_alias="$ref")


NeedStrength: TypeAlias = Literal["required", "recommended", "optional"]


class SlotNeed(ContractModel):
    """A slot this pack imports from whichever pack the project binds."""

    strength: NeedStrength = "required"

    @property
    def required(self) -> bool:
        return self.strength == "required"
