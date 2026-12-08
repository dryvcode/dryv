from __future__ import annotations

from typing import Literal

from dryv.engine.contracts.semantic import (
    CollectPart,
    DryvIR,
    InvokePart,
    Operation,
    OperationInputBinding,
    PresentPart,
    ValueRef,
    ViewContextRef,
)
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _registry_name,
    _require,
    _resolve_operation_port,
    _type_equal,
    _validate_group_reference,
    _validate_value_ref,
)
from dryv.engine.modules.semantic.validation.common.interaction import (
    _path_is_covered,
    _paths_overlap,
    _required_value_paths,
    _resolve_value_path_type,
    _resolve_view_context,
    _value_ref_type,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _context_value(
    ir: DryvIR,
    view_name: str,
    reference: ViewContextRef,
    path: str,
    diagnostics: list[RuntimeIRDiagnostic],
) -> ValueRef | None:
    expected_view = f"#/views/{view_name}"
    if reference.ref != expected_view:
        diagnostics.append(
            _error(
                "ir.view.context_scope_mismatch",
                "Part context bindings must reference context owned by the same View",
                path,
            )
        )
        return None
    value = _resolve_view_context(ir, reference)
    if value is None:
        diagnostics.append(
            _error(
                "ir.view.context_unresolved",
                f"View context {reference.context!r} does not resolve on {reference.ref!r}",
                path,
            )
        )
    return value


def _validate_present_part(
    ir: DryvIR,
    view_name: str,
    part_name: str,
    part: PresentPart,
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    path = _child("#/views", view_name, "parts", part_name)
    port_path = _child(path, "source", "port")
    if part.source.port.direction != "output":
        diagnostics.append(
            _error(
                "ir.part.present.port_invalid",
                "Present Part source must target an Operation output port",
                port_path,
            )
        )
        return diagnostics

    value = _resolve_operation_port(ir, part.source.port)
    if value is None:
        diagnostics.append(
            _error(
                "ir.part.present.port_unresolved",
                "Present Part source Operation output port does not resolve",
                port_path,
            )
        )
        return diagnostics

    selected_paths = [tuple(item) for item in part.source.select or []]
    for left_index, left_path in enumerate(selected_paths):
        for right_index in range(left_index + 1, len(selected_paths)):
            if _paths_overlap(left_path, selected_paths[right_index]):
                diagnostics.append(
                    _error(
                        "ir.part.present.path_conflict",
                        "Present selections must not contain overlapping paths",
                        _child(path, "source", "select", str(right_index)),
                    )
                )

    for index, selected in enumerate(part.source.select or []):
        if _resolve_value_path_type(ir, value, selected) is None:
            diagnostics.append(
                _error(
                    "ir.part.present.path_unresolved",
                    f"selected output path {selected!r} does not resolve",
                    _child(path, "source", "select", str(index)),
                )
            )

    if part.context is not None:
        operation_name = _registry_name(part.source.port.ref, "operations")
        operation = None if operation_name is None else ir.operations.get(operation_name)
        if operation_name is not None and operation is not None:
            diagnostics.extend(
                _validate_operation_input_bindings(
                    ir,
                    view_name,
                    _child(path, "context"),
                    "present",
                    operation_name,
                    operation,
                    part.context,
                )
            )
    return diagnostics


def _validate_collect_part(
    ir: DryvIR,
    view_name: str,
    part_name: str,
    part: CollectPart,
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    path = _child("#/views", view_name, "parts", part_name)
    port_path = _child(path, "target", "port")
    if part.target.port.direction != "input":
        diagnostics.append(
            _error(
                "ir.part.collect.port_invalid",
                "Collect Part target must reference an Operation input port",
                port_path,
            )
        )
        return diagnostics

    value = _resolve_operation_port(ir, part.target.port)
    if value is None:
        diagnostics.append(
            _error(
                "ir.part.collect.port_unresolved",
                "Collect Part target Operation input port does not resolve",
                port_path,
            )
        )
        return diagnostics

    collect_items = part.target.collect or []
    collect_paths = {tuple(item) for item in collect_items}
    context_items = part.target.context or []
    context_paths = {tuple(item.path) for item in context_items}

    if part.target.context is not None and part.target.collect is None:
        diagnostics.append(
            _error(
                "ir.part.collect.paths_required",
                "Collect paths must be explicit when View context also supplies input values",
                _child(path, "target", "collect"),
            )
        )

    for left_index, collect_item in enumerate(collect_items):
        left_path = tuple(collect_item)
        for right_index in range(left_index + 1, len(collect_items)):
            if _paths_overlap(left_path, tuple(collect_items[right_index])):
                diagnostics.append(
                    _error(
                        "ir.part.collect.path_overlap",
                        "Collect paths must not overlap",
                        _child(path, "target", "collect", str(right_index)),
                    )
                )

    for index, selected in enumerate(collect_items):
        if _resolve_value_path_type(ir, value, selected) is None:
            diagnostics.append(
                _error(
                    "ir.part.collect.path_unresolved",
                    f"collected input path {selected!r} does not resolve",
                    _child(path, "target", "collect", str(index)),
                )
            )

    for left_index, context_item in enumerate(context_items):
        left_path = tuple(context_item.path)
        for right_index in range(left_index + 1, len(context_items)):
            right_path = tuple(context_items[right_index].path)
            if _paths_overlap(left_path, right_path):
                diagnostics.append(
                    _error(
                        "ir.part.collect.context_conflict",
                        "Collect context bindings must not target overlapping input paths",
                        _child(path, "target", "context", str(right_index), "path"),
                    )
                )

    for collect_path in collect_paths:
        for context_path in context_paths:
            if _paths_overlap(collect_path, context_path):
                diagnostics.append(
                    _error(
                        "ir.part.collect.path_conflict",
                        "the same input meaning cannot be both collected and supplied by View context",
                        _child(path, "target"),
                    )
                )

    for index, binding in enumerate(context_items):
        binding_path = _child(path, "target", "context", str(index))
        target_type = _resolve_value_path_type(ir, value, binding.path)
        if target_type is None:
            diagnostics.append(
                _error(
                    "ir.part.collect.context_path_unresolved",
                    f"context target path {binding.path!r} does not resolve",
                    _child(binding_path, "path"),
                )
            )
        context_value = _context_value(
            ir,
            view_name,
            binding.source,
            _child(binding_path, "source"),
            diagnostics,
        )
        if (
            target_type is not None
            and context_value is not None
            and not _type_equal(_value_ref_type(context_value), target_type)
        ):
            diagnostics.append(
                _error(
                    "ir.part.collect.context_type_mismatch",
                    "View context value type does not match the target Operation input path",
                    binding_path,
                )
            )

    if part.target.collect is not None or part.target.context is not None:
        supplied = collect_paths | context_paths
        required = _required_value_paths(ir, value)
        for missing in sorted(path for path in required if not _path_is_covered(path, supplied)):
            diagnostics.append(
                _error(
                    "ir.part.collect.input_unsatisfied",
                    f"required Operation input path {list(missing)!r} is not satisfied",
                    _child(path, "target"),
                )
            )
    return diagnostics


def _validate_operation_input_bindings(
    ir: DryvIR,
    view_name: str,
    bindings_path: str,
    part_kind: Literal["present", "invoke"],
    operation_name: str,
    operation: Operation,
    bindings: list[OperationInputBinding],
) -> list[RuntimeIRDiagnostic]:
    """Check View context bindings that supply an Operation's inputs, for Present and Invoke Parts.

    Each binding targets an input field of the Part's Operation, once; its context value belongs to the
    View and has the input's type; every required input is supplied.
    """
    diagnostics: list[RuntimeIRDiagnostic] = []
    fields = {item.name: item for item in operation_input_fields(ir, operation)}
    whole_input_bound = False
    seen: set[str] = set()
    for index, binding in enumerate(bindings):
        binding_path = _child(bindings_path, str(index))
        target = binding.target
        target_name = _registry_name(target.ref, "operations")
        whole = target.field is None
        valid = (
            target_name == operation_name
            and target.direction == "input"
            and operation.input is not None
            and (
                (whole and operation.input.schema_ is not None)
                or (not whole and target.field in fields)
            )
        )
        if not valid:
            diagnostics.append(
                _error(
                    f"ir.part.{part_kind}.input_port_invalid",
                    f"{part_kind.capitalize()} context binding must target an input field of the Part's Operation",
                    _child(binding_path, "target"),
                )
            )
            continue
        key = target.field or ""
        if (whole and whole_input_bound) or (not whole and key in seen):
            diagnostics.append(
                _error(
                    f"ir.part.{part_kind}.input_port_duplicate",
                    f"Operation input {target.field or '(whole input)'!r} is bound more than once",
                    _child(binding_path, "target"),
                )
            )
            continue
        if whole:
            whole_input_bound = True
        else:
            seen.add(key)
        context_value = _context_value(
            ir,
            view_name,
            binding.source,
            _child(binding_path, "source"),
            diagnostics,
        )
        if context_value is None:
            continue
        expected = (
            operation.input.schema_ if whole and operation.input is not None else fields[key].value
        )
        if expected is None:
            continue
        if not _type_equal(_value_ref_type(context_value), _value_ref_type(expected)):
            diagnostics.append(
                _error(
                    f"ir.part.{part_kind}.context_type_mismatch",
                    "View context value type does not match the Part's Operation input",
                    binding_path,
                )
            )

    if not whole_input_bound:
        for name, item in fields.items():
            optional = item.field is not None and item.field.optional is True
            if name not in seen and not optional:
                diagnostics.append(
                    _error(
                        f"ir.part.{part_kind}.input_unbound",
                        f"Operation input field {name!r} is not supplied by View context",
                        bindings_path,
                    )
                )
    return diagnostics


def _validate_invoke_part(
    ir: DryvIR,
    view_name: str,
    part_name: str,
    part: InvokePart,
) -> list[RuntimeIRDiagnostic]:
    path = _child("#/views", view_name, "parts", part_name)
    operation_name = _registry_name(part.operation.ref, "operations")
    operation = None if operation_name is None else ir.operations.get(operation_name)
    if operation_name is None or operation is None:
        return [
            _error(
                "ir.part.invoke.operation_unresolved",
                f"invoked Operation {part.operation.ref!r} does not resolve",
                _child(path, "operation"),
            )
        ]
    return _validate_operation_input_bindings(
        ir,
        view_name,
        _child(path, "context"),
        "invoke",
        operation_name,
        operation,
        part.context or [],
    )


def _validate_views(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for view_name, view in ir.views.items():
        view_path = _child("#/views", view_name)
        diagnostics.extend(_validate_group_reference(ir, view.group, _child(view_path, "group")))

        for context_name, reference in view.context.items():
            diagnostics.extend(
                _validate_value_ref(ir, reference, _child(view_path, "context", context_name))
            )

        for part_name, part in view.parts.items():
            if isinstance(part, PresentPart):
                diagnostics.extend(_validate_present_part(ir, view_name, part_name, part))
            elif isinstance(part, CollectPart):
                diagnostics.extend(_validate_collect_part(ir, view_name, part_name, part))
            else:
                diagnostics.extend(_validate_invoke_part(ir, view_name, part_name, part))

        for presentation_name, presentation in view.presentations.items():
            presentation_path = _child(view_path, "presentations", presentation_name)
            diagnostics.extend(
                _require(
                    presentation.surface,
                    ir.surfaces,
                    registry_name="surfaces",
                    kind="surface",
                    code="ir.surface.unresolved_reference",
                    path=_child(presentation_path, "surface"),
                )
            )
            for index, peer in enumerate(presentation.peers or []):
                diagnostics.extend(
                    _require(
                        peer,
                        ir.views,
                        registry_name="views",
                        kind="view",
                        code="ir.view.unresolved_reference",
                        path=_child(presentation_path, "peers", str(index)),
                    )
                )
                if peer.ref == f"#/views/{view_name}":
                    diagnostics.append(
                        _error(
                            "ir.view.presentation_self_peer",
                            "a master-detail presentation cannot peer with its own View",
                            _child(presentation_path, "peers", str(index)),
                        )
                    )
    return diagnostics
