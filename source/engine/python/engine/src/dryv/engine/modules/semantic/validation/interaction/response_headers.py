"""Checks for the response headers an HTTP output declares."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, SchemaField, StringProperty
from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.contracts.semantic.definitions.properties import FileProperty
from dryv.engine.contracts.semantic.interfaces.facets import HttpOutputBinding
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import _child, _error, _registry_name
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

_MANAGED_HEADERS = frozenset({"content-type", "content-length", "transfer-encoding", "set-cookie"})


def validate_response_headers(
    ir: DryvIR, operation: Operation, binding: HttpOutputBinding, path: str
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    seen: set[str] = set()
    fields: dict[str, SchemaField] = {}
    output_schema = None
    if operation.output is not None:
        ref = operation.output.value.ref
        output_schema = _registry_name(ref, "schemas")
        if binding.member is not None:
            key = _registry_name(ref, "properties/unions")
            union = ir.properties.unions.get(key) if key else None
            member = None if union is None else union.members.get(binding.member)
            if member is not None and member.root.kind == "reference":
                output_schema = _registry_name(member.root.ref, "schemas")
    if output_schema is not None:
        fields = dict(effective_fields(ir, output_schema))
    response = binding.response
    if response.status in {204, 205, 304} and response.representations:
        diagnostics.append(
            _error(
                "ir.http.status_has_no_body",
                f"status {response.status} has no body; the response declares representations",
                _child(path, "response", "representations"),
            )
        )
    for index, name in enumerate(response.exclude):
        field = fields.get(name)
        if field is None or not field.optional or name in response.exclude[:index]:
            diagnostics.append(
                _error(
                    "ir.http.response_exclusion_invalid",
                    f"excluded response field {name!r} must be a distinct optional field of the "
                    "operation's output schema, so its absence stays a legal value",
                    _child(path, "response", "exclude", str(index)),
                )
            )
    if response.paging == "link-header":
        cursors = [name for name, field in fields.items() if field.cursor is True]
        primitive_ok = len(cursors) == 1 and fields[cursors[0]].optional
        if not primitive_ok:
            diagnostics.append(
                _error(
                    "ir.http.paging_invalid",
                    "a link-header page needs exactly one optional cursor field in the output "
                    "schema",
                    _child(path, "response", "paging"),
                )
            )
    if response.file is not None:
        file_path = _child(path, "response", "file")
        content = fields.get(response.file.content)
        content_primitive = (
            None
            if content is None or content.ref is None
            else ir.properties.primitives.get(content.ref.removeprefix("#/properties/primitives/"))
        )
        if (
            content is None
            or not isinstance(content_primitive, FileProperty)
            or content.array is not None
            or content.nullable
            or content.optional
        ):
            diagnostics.append(
                _error(
                    "ir.http.file_response_invalid",
                    "a file answer reads a required file field of the operation's output schema",
                    _child(file_path, "content"),
                )
            )
        for part in ("file_name", "content_type"):
            name = getattr(response.file, part)
            if name is None:
                continue
            source = fields.get(name)
            primitive = (
                None
                if source is None or source.ref is None
                else ir.properties.primitives.get(
                    source.ref.removeprefix("#/properties/primitives/")
                )
            )
            if (
                source is None
                or not isinstance(primitive, StringProperty)
                or source.array is not None
                or source.nullable
                or source.optional
            ):
                diagnostics.append(
                    _error(
                        "ir.http.file_response_invalid",
                        f"the {part.replace('_', ' ')} of a file answer reads a required string "
                        "field of the operation's output schema",
                        _child(file_path, part),
                    )
                )
        if response.representations or response.entity_tag is not None:
            diagnostics.append(
                _error(
                    "ir.http.file_response_invalid",
                    "a file answer has no representations and no entity tag",
                    file_path,
                )
            )
    if response.entity_tag is not None:
        tag_path = _child(path, "response", "entity_tag")
        source = fields.get(response.entity_tag)
        primitive = (
            None
            if source is None or source.ref is None
            else ir.properties.primitives.get(source.ref.removeprefix("#/properties/primitives/"))
        )
        if (
            source is None
            or not isinstance(primitive, StringProperty)
            or source.array is not None
            or source.nullable
            or source.optional
        ):
            diagnostics.append(
                _error(
                    "ir.http.entity_tag_invalid",
                    "the entity tag must read a required string field of the operation's output "
                    "schema",
                    tag_path,
                )
            )
        if any(header.name.lower() == "etag" for header in response.headers):
            diagnostics.append(
                _error(
                    "ir.http.entity_tag_duplicate",
                    "the response declares an ETag header and an entity tag; use the entity tag",
                    tag_path,
                )
            )
    for index, header in enumerate(binding.response.headers):
        header_path = _child(path, "response", "headers", str(index))
        key = header.name.lower()
        if key in _MANAGED_HEADERS:
            diagnostics.append(
                _error(
                    "ir.http.response_header_managed",
                    f"response header {header.name!r} is set by the transport and cannot be declared",
                    header_path,
                )
            )
        if key in seen:
            diagnostics.append(
                _error(
                    "ir.http.response_header_duplicate",
                    f"response header {header.name!r} is declared more than once",
                    header_path,
                )
            )
        seen.add(key)
        if header.field is not None:
            source = fields.get(header.field)
            primitive = (
                None
                if source is None or source.ref is None
                else ir.properties.primitives.get(
                    source.ref.removeprefix("#/properties/primitives/")
                )
            )
            if (
                source is None
                or not isinstance(primitive, StringProperty)
                or source.array is not None
                or source.nullable
                or source.optional
            ):
                diagnostics.append(
                    _error(
                        "ir.http.response_header_field_invalid",
                        f"response header {header.name!r} must read a required string field of the "
                        "operation's output schema",
                        header_path,
                    )
                )
    return diagnostics
