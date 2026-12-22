"""Which transports may carry a sequence, in which direction."""

from __future__ import annotations

from dryv.engine.contracts.semantic import BodyInput, DryvIR, HttpFacet, Operation
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

# JSON-RPC and WebSocket carry both directions; a request cannot be an event stream.
_REQUEST_KINDS = frozenset({"json-lines", "json-seq", "bytes", "text"})
_RESPONSE_KINDS = _REQUEST_KINDS | {"event-stream"}


def _http(facet: HttpFacet, operation: Operation, inputs: set[str], path: str) -> list[str]:
    problems: list[str] = []
    for binding in facet.inputs:
        streamed = inputs and (binding.port.field is None or binding.port.field in inputs)
        source = binding.source
        if streamed and not (
            isinstance(source, BodyInput) and source.representation.kind in _REQUEST_KINDS
        ):
            problems.append("a streamed input is a json-lines, json-seq, bytes or text body")
    if operation.output is None or not operation.output.stream:
        return problems
    responses = [binding.response for binding in facet.outputs]
    if not responses or any(
        not response.representations
        or any(item.kind not in _RESPONSE_KINDS for item in response.representations)
        for response in responses
    ):
        problems.append("a streamed output names event-stream, json-lines, json-seq, bytes or text")
    if facet.issue or any(
        response.exclude or any(header.field for header in response.headers)
        for response in responses
    ):
        problems.append("a streamed output cannot exclude fields or move them to headers")
    return problems


def _limits(
    ir: DryvIR, name: str, operation: Operation, inputs: set[str], output: bool
) -> list[RuntimeIRDiagnostic]:
    limits = operation.execution.stream
    if limits is None:
        return []
    path = _child("#/operations", name, "execution", "stream")
    diagnostics: list[RuntimeIRDiagnostic] = []
    if not inputs and not output:
        diagnostics.append(
            _error(
                "ir.stream.limits_without_stream",
                f"operation {name!r} declares stream limits but streams nothing",
                path,
            )
        )
        return diagnostics
    if limits.half_close is not None and not inputs:
        diagnostics.append(
            _error(
                "ir.stream.half_close_invalid",
                "half-close needs a streamed input the caller can finish sending",
                _child(path, "half_close"),
            )
        )
    if limits.pressure is not None and limits.buffer is None:
        diagnostics.append(
            _error(
                "ir.stream.pressure_unbounded",
                "a backpressure rule needs the buffer it applies to",
                _child(path, "pressure"),
            )
        )
    if limits.resume is not None and limits.resume.cursor is not None:
        cursor = next(
            (
                item
                for item in operation_input_fields(ir, operation)
                if item.name == limits.resume.cursor
            ),
            None,
        )
        if cursor is None or cursor.stream:
            diagnostics.append(
                _error(
                    "ir.stream.resume_cursor_invalid",
                    "the resume cursor names a non-streamed input of this operation",
                    _child(path, "resume", "cursor"),
                )
            )
    return diagnostics


def validate_streams(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, operation in ir.operations.items():
        inputs = {item.name for item in operation_input_fields(ir, operation) if item.stream}
        output = operation.output is not None and operation.output.stream is True
        diagnostics.extend(_limits(ir, name, operation, inputs, output))
        if not inputs and not output:
            continue
        path = _child("#/operations", name)
        problems: list[str] = []
        if output and operation.output is not None and operation.output.array is not None:
            problems.append("a streamed output is already a sequence and cannot be an array")
        if operation.facets.schedule is not None:
            problems.append("a schedule carries no stream")
        if operation.execution.job is not None:
            problems.append("a background job needs durable input and output values")
        if operation.execution.idempotency is not None:
            problems.append("a stream cannot be replayed")
        if operation.facets.http is not None:
            problems.extend(_http(operation.facets.http, operation, inputs, path))
        diagnostics.extend(
            _error("ir.stream.transport_invalid", f"operation {name!r}: {problem}", path)
            for problem in problems
        )
    return diagnostics
