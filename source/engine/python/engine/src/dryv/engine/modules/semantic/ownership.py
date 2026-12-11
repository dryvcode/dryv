"""Canonical declaration ownership: every ownable declaration names its Group and optional Feature."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Protocol

from dryv.engine.contracts.semantic import DryvIR, FeatureRef, GroupRef


@dataclass(frozen=True, slots=True)
class OwnedDeclaration:
    """One feature-ownable declaration and the owner refs it authored."""

    ref: str
    group: GroupRef
    feature: FeatureRef | None


class _Owned(Protocol):
    @property
    def group(self) -> GroupRef: ...

    @property
    def feature(self) -> FeatureRef | None: ...


def _registry(prefix: str, items: Mapping[str, _Owned]) -> Iterator[OwnedDeclaration]:
    for key, item in sorted(items.items()):
        yield OwnedDeclaration(ref=f"{prefix}{key}", group=item.group, feature=item.feature)


def iter_owned_declarations(ir: DryvIR) -> Iterator[OwnedDeclaration]:
    """Yield every feature-ownable declaration in deterministic registry order."""

    properties = ir.properties
    yield from _registry("#/properties/primitives/", properties.primitives)
    yield from _registry("#/properties/enums/", properties.enums)
    yield from _registry("#/properties/composites/", properties.composites)
    yield from _registry("#/properties/literals/", properties.literals)
    yield from _registry("#/properties/unions/", properties.unions)
    yield from _registry("#/properties/records/", properties.records)
    yield from _registry("#/properties/tuples/", properties.tuples)
    yield from _registry("#/properties/generics/", properties.generics)
    yield from _registry("#/properties/temporal/", properties.temporal)
    yield from _registry("#/schemas/", ir.schemas)
    yield from _registry("#/expressions/", ir.expressions)
    yield from _registry("#/policies/", ir.policies)
    yield from _registry("#/failures/", ir.failures)
    yield from _registry("#/events/", ir.events)
    yield from _registry("#/operations/", ir.operations)
    yield from _registry("#/workflows/", ir.workflows)
    yield from _registry("#/views/", ir.views)
