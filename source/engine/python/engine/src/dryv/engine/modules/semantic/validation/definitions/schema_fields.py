from __future__ import annotations

from dryv.engine.contracts.semantic import (
    DryvIR,
    FieldQuery,
    ReferenceTypeExpression,
    SchemaField,
    SchemaFieldRef,
    SourceFieldInput,
    TypeExpression,
)
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _effective_field,
    _effective_field_names,
    _error,
    _field_type,
    _reference_kind,
    _registry_name,
    _type_equal,
)
from dryv.engine.modules.semantic.validation.common.schema import (
    _resolve_effective_schema_field_ref,
    _schema_field_ref_type,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

_BASE_QUERY_OPERATORS = {"equal", "not-equal", "in", "not-in"}
_STRING_QUERY_OPERATORS = _BASE_QUERY_OPERATORS | {"contains", "starts-with", "ends-with"}
_NUMERIC_QUERY_OPERATORS = _BASE_QUERY_OPERATORS | {
    "greater-than",
    "greater-than-or-equal",
    "less-than",
    "less-than-or-equal",
    "between",
}
_TEMPORAL_QUERY_OPERATORS = _BASE_QUERY_OPERATORS | {"before", "after", "between"}
_ORDERED_ENUM_QUERY_OPERATORS = _BASE_QUERY_OPERATORS | {"before", "after", "between"}
_NULLABLE_QUERY_OPERATORS = {"is-null", "is-not-null"}
_OPTIONAL_QUERY_OPERATORS = {"exists", "not-exists"}
_ARRAY_QUERY_OPERATORS = {
    "contains",
    "contains-any",
    "contains-all",
    "is-empty",
    "is-not-empty",
}


def _base_query_capabilities(
    ir: DryvIR,
    field: SchemaField,
) -> tuple[set[str], bool, bool]:
    if field.ref is None:
        return set(), False, False
    target = _reference_kind(field.ref)
    if target is None:
        return set(), False, False
    kind, name = target
    allowed: set[str] = set()
    sortable = False
    searchable = False
    if kind == "primitive":
        prop = ir.properties.primitives.get(name)
        if prop is not None:
            if prop.type == "string":
                allowed = set(_STRING_QUERY_OPERATORS)
                searchable = True
                sortable = True
            elif prop.type == "number":
                allowed = set(_NUMERIC_QUERY_OPERATORS)
                sortable = True
            elif prop.type == "boolean":
                allowed = set(_BASE_QUERY_OPERATORS)
                sortable = True
    elif kind == "temporal":
        allowed = set(_TEMPORAL_QUERY_OPERATORS)
        sortable = True
    elif kind == "enum":
        enum = ir.properties.enums.get(name)
        allowed = set(_BASE_QUERY_OPERATORS)
        if enum is not None and enum.ordered:
            allowed = set(_ORDERED_ENUM_QUERY_OPERATORS)
            sortable = True
    elif kind == "literal":
        allowed = {"equal", "not-equal"}
    return allowed, sortable, searchable


def validate_field_query(
    ir: DryvIR,
    field: SchemaField,
    query: FieldQuery,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    allowed, sortable, searchable = _base_query_capabilities(ir, field)
    if field.nullable:
        allowed |= _NULLABLE_QUERY_OPERATORS
    if field.optional:
        allowed |= _OPTIONAL_QUERY_OPERATORS
    if field.array is not None:
        allowed |= _ARRAY_QUERY_OPERATORS
    target = None if field.ref is None else _reference_kind(field.ref)
    nested = target is not None and target[0] in {"schema", "composite"}

    diagnostics: list[RuntimeIRDiagnostic] = []
    for operator in query.filter or []:
        if operator not in allowed:
            diagnostics.append(
                _error(
                    "ir.field.query_operator_invalid",
                    f"query operator {operator!r} is not supported by this field target and usage",
                    _child(path, "filter"),
                )
            )
    if query.sort and not sortable:
        diagnostics.append(
            _error(
                "ir.field.query_sort_invalid",
                "sort is not supported by this field target",
                _child(path, "sort"),
            )
        )
    if query.search and not searchable:
        diagnostics.append(
            _error(
                "ir.field.query_search_invalid",
                "search is only supported by string primitive properties",
                _child(path, "search"),
            )
        )
    if query.allow_nested and not nested:
        diagnostics.append(
            _error(
                "ir.field.query_nested_invalid",
                "allow_nested requires a schema or composite field target",
                _child(path, "allow_nested"),
            )
        )
    return diagnostics


def validate_effective_field_ref(
    ir: DryvIR,
    reference: SchemaFieldRef,
    path: str,
) -> tuple[list[RuntimeIRDiagnostic], tuple[str, str, SchemaField] | None]:
    resolved = _resolve_effective_schema_field_ref(ir, reference)
    if resolved is not None:
        return [], resolved
    return [
        _error(
            "ir.schema.field_reference_unresolved",
            f"effective field {reference.field!r} does not resolve on {reference.ref!r}",
            path,
        )
    ], None


def validate_relation(
    ir: DryvIR,
    schema_name: str,
    field_name: str,
    field: SchemaField,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    deferred = field.deferred_relation
    if deferred is not None:
        deferred_diagnostics: list[RuntimeIRDiagnostic] = []
        if field.relation is not None:
            deferred_diagnostics.append(
                _error(
                    "ir.relation.deferred_with_relation",
                    "a field cannot declare both a relation and a deferred relation",
                    _child(path, "deferred_relation"),
                )
            )
        target_schema, _, deferred_target_field = deferred.target.rpartition(".")
        if target_schema in ir.schemas and any(
            name == deferred_target_field for name, _ in effective_fields(ir, target_schema)
        ):
            deferred_diagnostics.append(
                _error(
                    "ir.relation.deferred_target_exists",
                    f"deferred relation target {deferred.target!r} now exists; declare a real relation",
                    _child(path, "deferred_relation", "target"),
                )
            )
        if deferred_diagnostics:
            return deferred_diagnostics
    relation = field.relation
    if relation is None:
        return []
    diagnostics, target = validate_effective_field_ref(ir, relation.target, _child(path, "target"))
    if target is None:
        return diagnostics
    source_type = (
        None if field.ref is None else TypeExpression(root=ReferenceTypeExpression(ref=field.ref))
    )
    target_field = target[2]
    target_type = (
        None
        if target_field.ref is None
        else TypeExpression(root=ReferenceTypeExpression(ref=target_field.ref))
    )
    if (
        source_type is not None
        and target_type is not None
        and not _type_equal(source_type, target_type)
    ):
        diagnostics.append(
            _error(
                "ir.relation.type_mismatch",
                "relation source and target fields must have compatible types",
                _child(path, "target"),
            )
        )
    return diagnostics


def _relation_schema_identity(ir: DryvIR, schema_name: str) -> str:
    schema = ir.schemas.get(schema_name)
    if schema is None or schema.projection is None:
        return schema_name
    source = _registry_name(schema.projection.source.ref, "schemas")
    return schema_name if source is None else source


def validate_related(
    ir: DryvIR,
    schema_name: str,
    field: SchemaField,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    related = field.related
    if related is None:
        return []
    diagnostics, via = validate_effective_field_ref(ir, related.via, _child(path, "via"))
    if related.inverse is not None:
        inverse_diagnostics, _ = validate_effective_field_ref(
            ir, related.inverse, _child(path, "inverse")
        )
        diagnostics.extend(inverse_diagnostics)
    if via is None or field.ref is None:
        return diagnostics
    via_relation = via[2].relation
    related_schema = _registry_name(field.ref, "schemas")
    via_schema = _relation_schema_identity(ir, via[0])
    expected_related_schema = (
        None if related_schema is None else _relation_schema_identity(ir, related_schema)
    )
    expected_owner_schema = _relation_schema_identity(ir, schema_name)
    relation_target_schema = (
        None if via_relation is None else _registry_name(via_relation.target.ref, "schemas")
    )
    actual_owner_schema = (
        None
        if relation_target_schema is None
        else _relation_schema_identity(ir, relation_target_schema)
    )
    if (
        via_relation is None
        or expected_related_schema is None
        or via_schema != expected_related_schema
        or actual_owner_schema != expected_owner_schema
    ):
        diagnostics.append(
            _error(
                "ir.related.via_invalid",
                (
                    "related.via must belong to the related Schema and its relation "
                    "must target the owning Schema"
                ),
                _child(path, "via"),
            )
        )
    return diagnostics


def _port_type(port: object) -> TypeExpression | None:
    value = getattr(port, "value", None)
    ref = getattr(value, "ref", None)
    if not isinstance(ref, str):
        return None
    return TypeExpression(root=ReferenceTypeExpression(ref=ref))


def validate_field_sources(
    ir: DryvIR,
    schema_name: str,
    field_name: str,
    field: SchemaField,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    consumer_type = _field_type(ir, schema_name, field_name)
    for source_name, source in (field.sources or {}).items():
        source_path = _child(path, source_name)
        operation_name = _registry_name(source.output.ref, "operations")
        operation = None if operation_name is None else ir.operations.get(operation_name)
        if operation is None or source.output.direction != "output" or operation.output is None:
            diagnostics.append(
                _error(
                    "ir.source.output_invalid",
                    "field source output must reference an Operation's output",
                    _child(source_path, "output"),
                )
            )
            continue

        input_fields = {item.name: item for item in operation_input_fields(ir, operation)}
        seen_targets: set[str] = set()
        for index, binding in enumerate(source.inputs or []):
            input_path = _child(source_path, "inputs", str(index))
            target = binding.target
            target_name = _registry_name(target.ref, "operations")
            if (
                target_name != operation_name
                or target.direction != "input"
                or target.field not in input_fields
            ):
                diagnostics.append(
                    _error(
                        "ir.source.input_port_invalid",
                        "field source binding must target an input field of the source Operation",
                        _child(input_path, "target"),
                    )
                )
                continue
            target_field = target.field or ""
            if target_field in seen_targets:
                diagnostics.append(
                    _error(
                        "ir.source.input_port_duplicate",
                        f"source Operation input field {target_field!r} is bound more than once",
                        _child(input_path, "target"),
                    )
                )
                continue
            seen_targets.add(target_field)

            binding_type = consumer_type
            if isinstance(binding.source, SourceFieldInput):
                ref_diagnostics, _ = validate_effective_field_ref(
                    ir, binding.source.value, _child(input_path, "source", "value")
                )
                diagnostics.extend(ref_diagnostics)
                binding_type = _schema_field_ref_type(ir, binding.source.value)
            operation_input_type = _port_type(input_fields[target_field])
            if (
                binding_type is not None
                and operation_input_type is not None
                and not _type_equal(binding_type, operation_input_type)
            ):
                diagnostics.append(
                    _error(
                        "ir.source.input_type_mismatch",
                        "source input binding type does not match the Operation input port",
                        input_path,
                    )
                )

        for missing, item in input_fields.items():
            optional = item.field is not None and item.field.optional is True
            if missing in seen_targets or optional:
                continue
            diagnostics.append(
                _error(
                    "ir.source.input_port_unbound",
                    f"source Operation input field {missing!r} is not bound",
                    _child(source_path, "inputs"),
                )
            )
    return diagnostics


def cascade_cycle_nodes(ir: DryvIR, lifecycle: str) -> set[str]:
    edges: dict[str, set[str]] = {}
    for schema_name in ir.schemas:
        for field_name in _effective_field_names(ir, schema_name):
            field = _effective_field(ir, schema_name, field_name)
            relation = None if field is None else field.relation
            if relation is None or getattr(relation, lifecycle) != "cascade":
                continue
            target = _registry_name(relation.target.ref, "schemas")
            if target is not None:
                edges.setdefault(schema_name, set()).add(target)

    cycles: set[str] = set()

    def visit(node: str, active: tuple[str, ...]) -> None:
        if node in active:
            cycles.update(active[active.index(node) :])
            return
        for target in edges.get(node, set()):
            visit(target, (*active, node))

    for schema_name in edges:
        visit(schema_name, ())
    return cycles
