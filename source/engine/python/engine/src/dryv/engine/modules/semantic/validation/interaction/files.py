"""Rules for file and JSON document properties."""

from __future__ import annotations

import re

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


def _holds_file(ir: DryvIR, ref: str | None, seen: frozenset[str] = frozenset()) -> bool:
    name = None if ref is None else _registry_name(ref, "schemas")
    if name is None or name not in ir.schemas:
        return _is_file(ir, ref)
    if name in seen:
        return False
    return any(_holds_file(ir, field.ref, seen | {name}) for _, field in effective_fields(ir, name))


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
        fields = {item.name: item for item in operation_input_fields(ir, operation)}
        body = [
            item.source for item in http.inputs if item.source.kind in {"body", "form", "multipart"}
        ]
        encodings = {
            (source.kind, source.representation.kind, source.representation.media_type)
            if isinstance(source, BodyInput)
            else (source.kind, None, None)
            for source in body
        }
        if len(encodings) > 1:
            diagnostics.append(
                _error(
                    "ir.http.body_encoding_mixed",
                    "a request body has one encoding; use multipart for files with metadata",
                    _child(path, "inputs"),
                )
            )
        parts: set[str] = set()
        files = {
            item.name
            for item in fields.values()
            if item.value is not None and _holds_file(ir, item.value.ref)
        }
        for index, binding in enumerate(http.inputs):
            source = binding.source
            location = _child(path, "inputs", str(index), "source")
            part = fields.get(binding.port.field or "")
            if isinstance(source, MultipartInput):
                if part is None or (
                    part.name in files and (part.value is None or not _is_file(ir, part.value.ref))
                ):
                    diagnostics.append(
                        _error(
                            "ir.http.multipart_field_invalid",
                            "bind each multipart part to one input field, with file inputs bound directly",
                            location,
                        )
                    )
                if source.name in parts or not re.fullmatch(r'[^"\\\x00-\x1f\x7f]+', source.name):
                    diagnostics.append(
                        _error(
                            "ir.http.multipart_name_invalid",
                            "multipart names must be unique and contain no quotes, backslashes or control characters",
                            _child(location, "name"),
                        )
                    )
                parts.add(source.name)
            if isinstance(source, BodyInput) and source.representation.kind == "bytes":
                if (
                    len(body) != 1
                    or part is None
                    or part.optional
                    or (
                        not part.stream
                        and (
                            part.value is None
                            or not _is_file(ir, part.value.ref)
                            or (
                                part.field is not None
                                and (part.field.array is not None or part.field.nullable)
                            )
                        )
                    )
                ):
                    diagnostics.append(
                        _error(
                            "ir.http.bytes_body_invalid",
                            "a bytes body needs one required file or streamed input",
                            location,
                        )
                    )
                continue
            carries = bool(files) if binding.port.field is None else binding.port.field in files
            if not carries or isinstance(source, MultipartInput):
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
