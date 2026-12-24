"""An Operation's named input fields, whichever way its input is declared."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import TypeAdapter, ValidationError

from dryv.engine.contracts.semantic import (
    DryvIR,
    FieldArray,
    Operation,
    OperationInput,
    OperationPortRef,
    SchemaField,
    ValuePort,
    ValueRef,
)
from dryv.engine.contracts.semantic.interfaces.facets import BodyInput, HttpFacet

from .schemas import effective_field, effective_fields, ordered_effective_fields

_VALUE_REF: TypeAdapter[ValueRef] = TypeAdapter(ValueRef)


@dataclass(frozen=True, slots=True)
class InputField:
    """One named value an Operation receives.

    `field` is set when the input is a schema: the schema field this input field is.
    """

    name: str
    value: ValueRef | None
    field: SchemaField | None = None
    optional: bool = False
    sensitive: bool = False
    stream: bool = False
    array: FieldArray | None = None


def _field_value(field: SchemaField) -> ValueRef | None:
    if field.ref is None:
        return None
    try:
        return _VALUE_REF.validate_python({"$ref": field.ref})
    except ValidationError:
        return None


def _schema_name(reference: str) -> str | None:
    prefix = "#/schemas/"
    return reference.removeprefix(prefix) if reference.startswith(prefix) else None


def unknown_properties(ir: DryvIR, declared: OperationInput) -> str | None:
    """The input schema's choice, else the operation's."""

    if declared.schema_ is not None:
        schema = ir.schemas.get(declared.schema_.ref.removeprefix("#/schemas/"))
        if schema is not None and schema.unknown_properties is not None:
            return schema.unknown_properties
    return declared.unknown_properties


def operation_input_fields(ir: DryvIR, operation: Operation) -> tuple[InputField, ...]:
    """Inline fields in declaration order, or a schema input's fields in authored order (inherited first)."""

    declared = operation.input
    if declared is None:
        return ()
    if declared.fields is not None:
        return tuple(
            InputField(
                name=port.name or "",
                value=port.value,
                optional=port.optional is True,
                sensitive=port.sensitive is True,
                stream=port.stream is True,
                array=port.array,
            )
            for port in declared.fields
        )
    if declared.schema_ is None:
        return ()
    schema_name = _schema_name(declared.schema_.ref)
    if schema_name is None or schema_name not in ir.schemas:
        return ()
    return tuple(
        InputField(
            name=name,
            value=_field_value(field),
            field=field,
            optional=field.optional is True,
            sensitive=field.sensitive is True,
            array=field.array,
        )
        for name, field in ordered_effective_fields(ir, schema_name)
    )


def body_is_input(ir: DryvIR, operation: Operation, http: HttpFacet) -> bool:
    """A complete JSON input can use its own serializer, including field presence rules."""
    if operation.input is None or not http.inputs:
        return False
    names: set[str] = set()
    for binding in http.inputs:
        source = binding.source
        if not isinstance(source, BodyInput) or source.representation.kind != "json":
            return False
        if source.representation.media_type not in (None, "application/json"):
            return False
        name = binding.port.field
        if name is None:
            return len(http.inputs) == 1 and operation.input.schema_ is not None
        if name in names:
            return False
        names.add(name)
    fields = operation_input_fields(ir, operation)
    return not any(field.stream for field in fields) and names == {field.name for field in fields}


def operation_input_field(ir: DryvIR, operation: Operation, name: str) -> InputField | None:
    return next((item for item in operation_input_fields(ir, operation) if item.name == name), None)


def operation_port_value(
    ir: DryvIR, operation: Operation, reference: OperationPortRef
) -> ValueRef | None:
    """The schema or property a port reference ends at; None when it does not resolve."""

    value: ValueRef | None
    if reference.direction == "output":
        value = operation.output.value if operation.output is not None else None
    elif reference.field is None:
        # The whole input: valid when the input is one schema.
        value = operation.input.schema_ if operation.input is not None else None
    else:
        found = operation_input_field(ir, operation, reference.field)
        value = found.value if found is not None else None
    for segment in reference.path or ():
        schema_name = None if value is None else _schema_name(value.ref)
        nested = None if schema_name is None else effective_field(ir, schema_name, segment)
        value = None if nested is None else _field_value(nested)
    return value


def holds_sensitive(ir: DryvIR, value: ValueRef | None, seen: frozenset[str] = frozenset()) -> bool:
    """Whether a value is a schema with a sensitive field, at any depth."""

    schema_name = None if value is None else _schema_name(value.ref)
    if schema_name is None or schema_name in seen:
        return False
    return any(
        field.sensitive is True or holds_sensitive(ir, _field_value(field), seen | {schema_name})
        for _, field in effective_fields(ir, schema_name)
    )


def policy_includers(ir: DryvIR, reference: str) -> frozenset[str]:
    """Every other policy whose holder also passes this one, directly or through another."""

    found: set[str] = set()
    pending = [reference]
    while pending:
        included = pending.pop()
        for name, policy in ir.policies.items():
            includer = f"#/policies/{name}"
            if includer not in found and any(x.ref == included for x in policy.includes or []):
                found.add(includer)
                pending.append(includer)
    return frozenset(found - {reference})


def guaranteed_policies(ir: DryvIR, operation: Operation) -> frozenset[str]:
    """The policies a caller of this operation has certainly passed themselves.

    A policy that another one includes can be passed through the includer, so nothing it
    provides may be relied on.
    """

    return frozenset(ref for ref in operation.access.required() if not policy_includers(ir, ref))


def workflow_step_inputs(operation: Operation) -> list[ValuePort]:
    """How workflow steps, which still bind by position, see an Operation's input:
    a schema input is one position, inline fields are one position each."""
    declared = operation.input
    if declared is None:
        return []
    if declared.schema_ is not None:
        return [ValuePort(value=declared.schema_)]
    return list(declared.fields or [])


def rpc_method(operation_name: str, operation: Operation) -> str | None:
    """The JSON-RPC method of an Operation with an `rpc` facet: the explicit one, else `<feature>.<operation>`."""

    facet = operation.facets.rpc
    if facet is None:
        return None
    if facet.method is not None:
        return facet.method
    # An rpc operation without a feature is rejected; the group only names it in that diagnostic.
    owner = operation.feature or operation.group
    # Authored keys are qualified (`group.name`); a method uses only the last part of each.
    feature = owner.ref.rsplit("/", 1)[-1].rsplit(".", 1)[-1]
    return f"{feature}.{operation_name.rsplit('.', 1)[-1]}"


def batch_selector(ir: DryvIR, operation: Operation) -> InputField | None:
    """One bounded array matched against one scalar primary key denotes an atomic set."""
    if operation.mutation is not None:
        for binding in operation.mutation.select:
            source = binding.value
            if source.kind == "input" and source.port.field:
                port = operation_input_field(ir, operation, source.port.field)
                if port and port.array is not None:
                    return port
    return None
