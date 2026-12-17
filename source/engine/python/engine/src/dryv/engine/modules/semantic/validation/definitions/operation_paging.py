"""A handwritten operation's own paging names real input and output fields."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.modules.semantic.operations import operation_input_field
from dryv.engine.modules.semantic.schemas import effective_field
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

_INPUTS = {
    "keyset": {"after", "limit"},
    "offset": {"offset", "limit"},
    "pages": {"page", "size"},
}
_OUTPUTS = {
    "keyset": {"items", "next"},
    "offset": {"items", "total", "limit", "offset"},
    "pages": {"items", "total", "pages", "page", "size"},
}
_REQUIRED_OUTPUT = {"keyset": {"items", "next"}, "offset": {"items"}, "pages": {"items"}}


def validate_operation_paging(
    ir: DryvIR, operation: Operation, path: str
) -> list[RuntimeIRDiagnostic]:
    paging = operation.paging
    if paging is None:
        return []
    where = _child(path, "paging")
    problems: list[str] = []
    if operation.query is not None:
        problems.append("an operation with a read pages through the read; remove paging")
    inputs, outputs = _INPUTS[paging.kind], _OUTPUTS[paging.kind]
    if set(paging.inputs) != inputs:
        problems.append(f"a {paging.kind} paging names the inputs {', '.join(sorted(inputs))}")
    if not set(paging.outputs) <= outputs or not _REQUIRED_OUTPUT[paging.kind] <= set(
        paging.outputs
    ):
        problems.append(
            f"a {paging.kind} paging names the outputs {', '.join(sorted(outputs))}; "
            f"{', '.join(sorted(_REQUIRED_OUTPUT[paging.kind]))} are required"
        )
    for role, name in paging.inputs.items():
        if operation_input_field(ir, operation, name) is None:
            problems.append(f"paging {role} names the input field {name!r}, which is not there")
    schema = (
        None
        if operation.output is None or not operation.output.value.ref.startswith("#/schemas/")
        else operation.output.value.ref.removeprefix("#/schemas/")
    )
    if schema is None:
        problems.append("paging needs an output schema that carries the page")
    else:
        for role, name in paging.outputs.items():
            found = effective_field(ir, schema, name)
            if found is None:
                problems.append(
                    f"paging {role} names the output field {name!r}, which is not there"
                )
            elif role == "items" and found.array is None:
                problems.append(f"the paging items field {name!r} must be an array")
    return [_error("ir.operation.paging_invalid", message, where) for message in problems]
