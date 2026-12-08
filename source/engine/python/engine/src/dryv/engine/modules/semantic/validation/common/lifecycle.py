from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .refs import _child, _reference_kind


def _property_definition(ir: DryvIR, kind: str, name: str) -> object | None:
    if kind == "primitive":
        return ir.properties.primitives.get(name)
    if kind == "enum":
        return ir.properties.enums.get(name)
    if kind == "composite":
        return ir.properties.composites.get(name)
    if kind == "literal":
        return ir.properties.literals.get(name)
    if kind == "union":
        return ir.properties.unions.get(name)
    if kind == "record":
        return ir.properties.records.get(name)
    if kind == "tuple":
        return ir.properties.tuples.get(name)
    if kind == "generic":
        return ir.properties.generics.get(name)
    if kind == "temporal":
        return ir.properties.temporal.get(name)
    return None


def _validate_property_reference_lifecycle(
    ir: DryvIR,
    kind: str,
    name: str,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    definition = _property_definition(ir, kind, name)
    if definition is None:
        return []
    if getattr(definition, "removed", False):
        return [
            RuntimeIRDiagnostic(
                severity="error",
                code="ir.property.removed_reference",
                message=f"property {name!r} has been removed and cannot be referenced",
                path=path,
            )
        ]
    deprecated = getattr(definition, "deprecated", None)
    if deprecated is not None:
        replacement = (
            ""
            if deprecated.replaced_by is None
            else f"; use {deprecated.replaced_by.ref!r} instead"
        )
        return [
            RuntimeIRDiagnostic(
                severity="warning",
                code="ir.property.deprecated_reference",
                message=(
                    f"property {name!r} is deprecated since {deprecated.since!r}: "
                    f"{deprecated.reason}{replacement}"
                ),
                path=path,
            )
        ]
    return []


def _validate_property_lifecycle_references(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    """Validate every canonical property $ref in the complete Runtime IR graph."""

    diagnostics: list[RuntimeIRDiagnostic] = []
    document = ir.model_dump(by_alias=True, exclude_none=True)

    def visit(value: object, path: str) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                child_path = _child(path, str(key))
                if key == "$ref" and isinstance(item, str):
                    target = _reference_kind(item)
                    if target is not None and target[0] != "schema":
                        diagnostics.extend(
                            _validate_property_reference_lifecycle(
                                ir,
                                target[0],
                                target[1],
                                child_path,
                            )
                        )
                else:
                    visit(item, child_path)
            return
        if isinstance(value, list):
            for index, item in enumerate(value):
                visit(item, _child(path, str(index)))

    visit(document, "#")
    return diagnostics
