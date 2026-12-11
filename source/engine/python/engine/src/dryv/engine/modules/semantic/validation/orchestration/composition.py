from __future__ import annotations

from collections.abc import Mapping, Sequence

from dryv.engine.contracts.semantic import DryvIR, Reference
from dryv.engine.modules.semantic.ownership import iter_owned_declarations
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _registry_name,
    _require,
    _validate_group_reference,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _validate_refs(
    path: str,
    field_name: str,
    registry_name: str,
    references: Sequence[Reference],
    registry: Mapping[str, object],
    kind: str,
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for index, reference in enumerate(references):
        diagnostics.extend(
            _require(
                reference,
                registry,
                registry_name=registry_name,
                kind=kind,
                code="ir.composition.unresolved_reference",
                path=_child(path, field_name, str(index)),
            )
        )
    return diagnostics


def _validate_ownership(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    """Each declaration's optional Feature must exist and belong to the declaration's Group."""

    diagnostics: list[RuntimeIRDiagnostic] = []
    for declaration in iter_owned_declarations(ir):
        if declaration.feature is None:
            continue
        path = _child(declaration.ref, "feature")
        diagnostics.extend(
            _require(
                declaration.feature,
                ir.features,
                registry_name="features",
                kind="feature",
                code="ir.feature.unresolved_reference",
                path=path,
            )
        )
        feature_name = _registry_name(declaration.feature.ref, "features")
        feature = None if feature_name is None else ir.features.get(feature_name)
        if feature is not None and feature.group.ref != declaration.group.ref:
            diagnostics.append(
                _error(
                    "ir.feature.group_mismatch",
                    (
                        f"declaration group {declaration.group.ref!r} must match its feature's "
                        f"group {feature.group.ref!r}"
                    ),
                    path,
                )
            )
    return diagnostics


def _validate_composition(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, surface in ir.surfaces.items():
        diagnostics.extend(
            _validate_group_reference(
                ir,
                surface.group,
                _child("#/surfaces", name, "group"),
            )
        )

    for name, feature in ir.features.items():
        path = _child("#/features", name)
        diagnostics.extend(_validate_group_reference(ir, feature.group, _child(path, "group")))
    diagnostics.extend(_validate_ownership(ir))

    for name, application in ir.applications.items():
        path = _child("#/applications", name)
        diagnostics.extend(_validate_group_reference(ir, application.group, _child(path, "group")))
        diagnostics.extend(
            _validate_refs(path, "groups", "groups", application.groups, ir.groups, "group")
        )
        diagnostics.extend(
            _validate_refs(
                path,
                "policies",
                "policies",
                application.policies,
                ir.policies,
                "policy",
            )
        )
        diagnostics.extend(
            _validate_refs(
                path,
                "surfaces",
                "surfaces",
                application.surfaces,
                ir.surfaces,
                "surface",
            )
        )
        if application.theme is not None:
            diagnostics.extend(
                _require(
                    application.theme,
                    ir.themes,
                    registry_name="themes",
                    kind="theme",
                    code="ir.composition.unresolved_reference",
                    path=_child(path, "theme"),
                )
            )
        application_surfaces = {item.ref for item in application.surfaces}
        for destination_name, destination in application.destinations.items():
            destination_path = _child(path, "destinations", destination_name)
            view_name = _registry_name(destination.view.ref, "views")
            view = None if view_name is None else ir.views.get(view_name)
            if view is None:
                diagnostics.append(
                    _error(
                        "ir.navigation.unresolved_view",
                        f"destination View {destination.view.ref!r} does not resolve",
                        _child(destination_path, "view"),
                    )
                )
                continue
            if destination.presentation is not None:
                presentation = view.presentations.get(destination.presentation)
                if presentation is None:
                    diagnostics.append(
                        _error(
                            "ir.navigation.presentation_unresolved",
                            f"View {destination.view.ref!r} has no presentation "
                            f"{destination.presentation!r}",
                            _child(destination_path, "presentation"),
                        )
                    )
                    continue
                reachable = presentation.surface.ref in application_surfaces
            else:
                reachable = any(
                    presentation.surface.ref in application_surfaces
                    for presentation in view.presentations.values()
                )
            if not reachable:
                diagnostics.append(
                    _error(
                        "ir.navigation.surface_unreachable",
                        "destination View must have a presentation on an Application Surface",
                        destination_path,
                    )
                )
        for transition_name, transition in application.transitions.items():
            transition_path = _child(path, "transitions", transition_name)
            for field_name, destination_name in (
                ("from", transition.source),
                ("to", transition.target),
            ):
                if destination_name not in application.destinations:
                    diagnostics.append(
                        _error(
                            "ir.navigation.destination_unresolved",
                            f"transition destination {destination_name!r} does not exist",
                            _child(transition_path, field_name),
                        )
                    )
            if transition.operation is not None:
                diagnostics.extend(
                    _require(
                        transition.operation,
                        ir.operations,
                        registry_name="operations",
                        kind="operation",
                        code="ir.navigation.operation_unresolved",
                        path=_child(transition_path, "operation"),
                    )
                )
            target = application.destinations.get(transition.target)
            target_name = None if target is None else _registry_name(target.view.ref, "views")
            target_view = None if target_name is None else ir.views.get(target_name)
            if (
                transition.kind == "overlay"
                and target_view is not None
                and not any(
                    getattr(part, "flow", None) == "overlay" for part in target_view.parts.values()
                )
            ):
                diagnostics.append(
                    _error(
                        "ir.navigation.overlay_target_invalid",
                        "overlay transitions must target a View with an overlay collect Part",
                        _child(transition_path, "to"),
                    )
                )
    return diagnostics
