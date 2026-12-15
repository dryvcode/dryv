"""Rules for file and JSON document properties."""

from __future__ import annotations

from dryv.engine.contracts.semantic import (
    BodyInput,
    DryvIR,
    MultipartInput,
)
from dryv.engine.contracts.semantic.definitions.properties import FileProperty, JsonProperty
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _registry_name,
    _require,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _is_file(ir: DryvIR, ref: str | None) -> bool:
    name = None if ref is None else _registry_name(ref, "properties/primitives")
    return name is not None and isinstance(ir.properties.primitives.get(name), FileProperty)


def _holds_file(ir: DryvIR, ref: str | None) -> bool:
    name = None if ref is None else _registry_name(ref, "schemas")
    if name is None or name not in ir.schemas:
        return _is_file(ir, ref)
    return any(_is_file(ir, field.ref) for _, field in effective_fields(ir, name))


def validate_files(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, item in ir.properties.primitives.items():
        if isinstance(item, JsonProperty) and item.document is not None:
            diagnostics.extend(
                _require(
                    item.document,
                    ir.schemas,
                    registry_name="schemas",
                    kind="schema",
                    code="ir.schema.unresolved_reference",
                    path=_child("#/properties/primitives", name, "document"),
                )
            )
    for name, schema in ir.schemas.items():
        if schema.facets is None or schema.facets.storage is None:
            continue
        for field_name, field in effective_fields(ir, name):
            if _is_file(ir, field.ref):
                diagnostics.append(
                    _error(
                        "ir.file.storage_unsupported",
                        f"stored schema {name!r} declares file field {field_name!r}; store the "
                        "file in application code and keep its reference",
                        _child("#/schemas", name, "fields", field_name),
                    )
                )
    for name, operation in ir.operations.items():
        http = operation.facets.http
        if http is None:
            continue
        path = _child("#/operations", name, "facets", "http")
        files = {
            item.name
            for item in operation_input_fields(ir, operation)
            if item.value is not None and _holds_file(ir, item.value.ref)
        }
        for index, binding in enumerate(http.inputs):
            source = binding.source
            carries = bool(files) if binding.port.field is None else binding.port.field in files
            if not carries or isinstance(source, MultipartInput):
                continue
            if isinstance(source, BodyInput) and source.representation.kind == "bytes":
                continue
            diagnostics.append(
                _error(
                    "ir.http.file_transport_invalid",
                    "a file input travels as multipart or as a bytes body",
                    _child(path, "inputs", str(index), "source"),
                )
            )
        json_output = any(
            representation.kind == "json"
            for binding in http.outputs
            for representation in binding.response.representations
        )
        if json_output and operation.output and _is_file(ir, operation.output.value.ref):
            diagnostics.append(
                _error(
                    "ir.http.file_transport_invalid",
                    "a file output cannot be written as JSON",
                    _child(path, "outputs"),
                )
            )
    return diagnostics
