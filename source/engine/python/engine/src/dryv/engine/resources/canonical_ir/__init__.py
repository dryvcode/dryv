from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from importlib.resources import files
from typing import get_args

from dryv.engine.contracts.generation.packs.selection import (
    SUBJECT_FACETS,
    SUBJECT_KINDS,
    SUBJECT_ROLES,
    SelectionSubject,
)
from dryv.engine.contracts.semantic import DryvIR, SemanticMetadata
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from dryv.engine.modules.semantic.validation import validate_runtime_ir

CanonicalScenarioName = str


@dataclass(frozen=True, slots=True)
class CanonicalIRScenario:
    name: CanonicalScenarioName
    content: str
    ir: DryvIR
    application: str


def canonical_ir_scenario_names() -> tuple[CanonicalScenarioName, ...]:
    return ("complete",)


def load_canonical_ir_scenario(name: CanonicalScenarioName = "complete") -> CanonicalIRScenario:
    if name not in canonical_ir_scenario_names():
        supported = ", ".join(canonical_ir_scenario_names())
        raise ValueError(f"unknown canonical IR scenario {name!r}; expected one of: {supported}")

    content = (
        files("dryv.engine.resources.canonical_ir")
        .joinpath(f"{name}.yaml")
        .read_text(encoding="utf-8")
    )
    document = loads(content, format=DocumentFormat.YAML)
    if not isinstance(document, DryvIR):
        raise RuntimeError(f"canonical IR scenario {name!r} did not load as Runtime IR")

    validation = validate_runtime_ir(document)
    if not validation.valid:
        details = "; ".join(
            f"{diagnostic.code} at {diagnostic.path}: {diagnostic.message}"
            for diagnostic in validation.diagnostics
            if diagnostic.severity == "error"
        )
        raise RuntimeError(f"canonical IR scenario {name!r} is semantically invalid: {details}")

    # Exercise a concrete provider even when the same operation is relayed elsewhere.
    return CanonicalIRScenario(
        name=name, content=content, ir=document, application="AccountsService"
    )


def canonical_ir_scenarios() -> tuple[CanonicalIRScenario, ...]:
    return tuple(load_canonical_ir_scenario(name) for name in canonical_ir_scenario_names())


def _has_tags(values: Iterable[SemanticMetadata]) -> bool:
    return any(value.tags is not None and len(value.tags) > 0 for value in values)


def canonical_ir_coverage_gaps(ir: DryvIR) -> tuple[str, ...]:
    """Return selection vocabulary not exercised by the canonical Runtime IR."""

    subject_values: dict[str, tuple[SemanticMetadata, ...]] = {
        "property.primitive": tuple(ir.properties.primitives.values()),
        "property.enum": tuple(ir.properties.enums.values()),
        "property.composite": tuple(ir.properties.composites.values()),
        "property.literal": tuple(ir.properties.literals.values()),
        "property.union": tuple(ir.properties.unions.values()),
        "property.record": tuple(ir.properties.records.values()),
        "property.tuple": tuple(ir.properties.tuples.values()),
        "property.generic": tuple(ir.properties.generics.values()),
        "property.temporal": tuple(ir.properties.temporal.values()),
        "schema": tuple(ir.schemas.values()),
        "expression": tuple(ir.expressions.values()),
        "policy": tuple(ir.policies.values()),
        "failure": tuple(ir.failures.values()),
        "event": tuple(ir.events.values()),
        "operation": tuple(ir.operations.values()),
        "view": tuple(ir.views.values()),
        "view.part": tuple(part for view in ir.views.values() for part in view.parts.values()),
        "workflow": tuple(ir.workflows.values()),
        "surface": tuple(ir.surfaces.values()),
    }

    gaps: list[str] = []
    for subject in get_args(SelectionSubject):
        values = subject_values[subject]
        if not values:
            gaps.append(f"subject:{subject}")
        if not _has_tags(values):
            gaps.append(f"classifier:{subject}:tags")

    role_values: dict[str, set[str]] = {
        "schema": {str(item.role) for item in ir.schemas.values() if item.role is not None},
        "operation": {str(item.role) for item in ir.operations.values() if item.role is not None},
        "view": {str(item.role) for item in ir.views.values() if item.role is not None},
        "policy": {str(item.role) for item in ir.policies.values() if item.role is not None},
        "event": {str(item.role) for item in ir.events.values() if item.role is not None},
        "workflow": {str(item.role) for item in ir.workflows.values() if item.role is not None},
    }
    for subject, expected in SUBJECT_ROLES.items():
        for value in sorted(expected - role_values.get(subject, set())):
            gaps.append(f"classifier:{subject}:role:{value}")

    facet_values: dict[str, set[str]] = {
        "schema": {
            "storage"
            for item in ir.schemas.values()
            if item.facets is not None and item.facets.storage is not None
        },
        "operation": {
            facet
            for item in ir.operations.values()
            for facet, present in (
                ("http", item.facets.http is not None),
                ("websocket", item.facets.websocket is not None),
                ("rpc", item.facets.rpc is not None),
                ("schedule", item.facets.schedule is not None),
            )
            if present
        },
    }
    for subject, expected in SUBJECT_FACETS.items():
        for value in sorted(expected - facet_values.get(subject, set())):
            gaps.append(f"classifier:{subject}:facet:{value}")

    kind_values = {"surface": {item.kind for item in ir.surfaces.values()}}
    for subject, expected in SUBJECT_KINDS.items():
        for value in sorted(expected - kind_values.get(subject, set())):
            gaps.append(f"classifier:{subject}:kind:{value}")

    return tuple(sorted(gaps))


__all__ = [
    "CanonicalIRScenario",
    "CanonicalScenarioName",
    "canonical_ir_coverage_gaps",
    "canonical_ir_scenario_names",
    "canonical_ir_scenarios",
    "load_canonical_ir_scenario",
]
