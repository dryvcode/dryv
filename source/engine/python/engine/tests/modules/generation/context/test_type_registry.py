from __future__ import annotations

import re

from dryv.engine.modules.generation.context import (
    CONTEXT_TYPE_BY_KEY,
    CONTEXT_TYPES,
    ContextFieldDefinition,
)
from dryv.engine.modules.generation.context.catalogue import CONTEXT_TYPE_REGISTRATIONS


def _field(type_key: str, field_name: str) -> ContextFieldDefinition:
    definition = CONTEXT_TYPE_BY_KEY[type_key]
    return next(field for field in definition.fields if field.name == field_name)


def test_registry_contains_all_primary_context_types() -> None:
    expected = {
        "name",
        "semantic-link",
        "semantic-value",
        "primitive-property",
        "enum-property",
        "composite-property",
        "literal-property",
        "union-property",
        "record-property",
        "tuple-property",
        "generic-property",
        "temporal-property",
        "schema",
        "expression",
        "policy",
        "failure",
        "event",
        "operation",
        "view",
        "view-part",
        "workflow",
        "surface",
        "application",
        "group",
        "feature",
        "pack",
        "file",
        "type",
    }

    assert expected <= set(CONTEXT_TYPE_BY_KEY)


def test_object_type_fields_retain_their_traversable_item_contract() -> None:
    assert _field("object-type", "fields").targets[0].key == "object-type-field"
    assert _field("object-type-field", "name").targets[0].key == "name"
    assert _field("object-type-field", "type").targets[0].key == "type"


def test_registry_reuses_semantic_value_instead_of_copying_fields() -> None:
    schema_value = _field("schema-field", "value")
    composite_value = _field("composite-field", "value")

    assert schema_value.targets[0].key == "semantic-value"
    assert composite_value.targets[0].key == "semantic-value"
    assert schema_value.composition == "borrowed"
    assert composite_value.composition == "borrowed"
    assert schema_value.reference_boundary == "full-context"


def test_recursive_schema_value_cycle_is_represented_by_type_references() -> None:
    schema_value = _field("schema-field", "value")
    nested_schema = _field("semantic-value", "schema")

    assert schema_value.targets[0].key == "semantic-value"
    assert nested_schema.targets[0].key == "schema"
    assert nested_schema.composition == "borrowed"


def test_recursive_type_graph_is_finite_and_explicit() -> None:
    type_definition = CONTEXT_TYPE_BY_KEY["type"]

    assert type_definition.kind == "recursive-root"
    assert {variant.key for variant in type_definition.variants} == {
        "primitive-type",
        "reference-type",
        "literal-type",
        "array-type",
        "tuple-type",
        "record-type",
        "object-type",
        "union-type",
        "parameter-type",
        "generic-type",
        "nullable-type",
    }
    assert type_definition.fields == ()


def test_pack_inputs_and_file_symbols_are_bounded_named_maps() -> None:
    pack_inputs = CONTEXT_TYPE_BY_KEY["pack-inputs"]
    file_symbols = CONTEXT_TYPE_BY_KEY["file-symbols"]

    assert pack_inputs.kind == "named-map"
    assert pack_inputs.named_map_key_policy == "pack-input-declaration"
    assert file_symbols.kind == "named-map"
    assert file_symbols.named_map_key_policy == "planned-symbol-declaration"


def test_file_dependencies_and_exports_preserve_planner_order() -> None:
    dependencies = _field("file", "dependencies")
    exports = _field("file", "exports")

    assert dependencies.ordering == "planner"
    assert exports.ordering == "planner"
    assert dependencies.source == "planning"
    assert exports.source == "planning"


def test_file_context_groups_optional_module_provider_slot() -> None:
    providers = _field("file-dependency-groups", "module_provider")
    representation = _field("generated-representations", "module_provider")

    assert providers.cardinality == "collection"
    assert providers.source == "planning"
    assert providers.ordering == "planner"
    assert representation.cardinality == "optional"
    assert representation.source == "planning"


def test_name_fields_are_routed_to_naming_provider() -> None:
    schema_name = _field("schema", "name")

    assert schema_name.source == "derived"
    assert schema_name.provider == "naming"
    assert schema_name.targets[0].key == "name"


def test_classifications_and_presence_facts_use_derived_provenance() -> None:
    fields = (
        _field("semantic-value", "is"),
        _field("primitive-property", "is"),
        _field("http-facet", "is"),
        _field("relation", "on_delete_is"),
        _field("length", "has_min"),
        _field("primitive-constraints", "has_unsigned"),
    )

    assert {(field.source, field.provider) for field in fields} == {("derived", "derived")}


def test_registry_order_is_deterministic() -> None:
    keys = [definition.key for definition in CONTEXT_TYPES]

    assert keys == sorted(keys)
    assert len(keys) == len(set(keys))


def test_every_renderer_field_name_is_lower_snake_case() -> None:
    pattern = re.compile(r"^[a-z][a-z0-9_]*$")

    for definition in CONTEXT_TYPES:
        for field in definition.fields:
            assert pattern.fullmatch(field.name), f"{definition.key}.{field.name}"


def test_every_catalogued_context_type_is_registered_exactly_once() -> None:
    catalogued = [registration.key for registration in CONTEXT_TYPE_REGISTRATIONS]

    assert len(catalogued) == len(set(catalogued))
    assert set(catalogued) == set(CONTEXT_TYPE_BY_KEY)


def test_schema_field_reaches_primitive_constraints_through_reused_contracts() -> None:
    schema_value = _field("schema-field", "value")
    value_property = _field("semantic-value", "property")
    primitive_branch = _field("property-semantic-value", "primitive")
    constraints = _field("primitive-property", "constraints")
    precision = _field("primitive-constraints", "precision")
    scale = _field("primitive-constraints", "scale")

    assert schema_value.targets[0].key == "semantic-value"
    assert value_property.targets[0].key == "property-semantic-value"
    assert primitive_branch.targets[0].key == "primitive-property"
    assert constraints.targets[0].key == "primitive-constraints"
    assert precision.cardinality == "optional"
    assert scale.cardinality == "optional"
