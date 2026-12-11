from __future__ import annotations

from dryv.engine.contracts.generation.context.common import ContextModel


class UnitDependencyContext(ContextModel):
    name: str
    version: str


class UnitDependenciesContext(ContextModel):
    """Dependencies declared by every pack generating into the unit, merged by scope."""

    runtime: list[UnitDependencyContext]
    dev: list[UnitDependencyContext]


class UnitContext(ContextModel):
    """The generated unit (code destination) the current file belongs to."""

    destination: str
    dependencies: UnitDependenciesContext
