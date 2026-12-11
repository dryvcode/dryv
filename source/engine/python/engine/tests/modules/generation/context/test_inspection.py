from __future__ import annotations

import pytest

from dryv.engine.modules.generation.context.inspection import context_catalog, context_path
from dryv.engine.modules.generation.templates.paths import (
    InvocationEnvelope,
    parse_path,
    validate_path,
)


def test_catalog_lists_roots_and_types_deterministically() -> None:
    first, second = context_catalog(), context_catalog()
    assert first == second
    roots = {item.path for item in first.roots}
    assert {"schema", "schemas", "file", "pack"} <= roots
    types = {item.key: item for item in first.types}
    classification = types["semantic-value-classification"]
    boolean = next(field for field in classification.fields if field.name == "boolean")
    assert (boolean.cardinality, boolean.source, boolean.provider) == ("one", "derived", "derived")


def test_path_shows_the_last_field_with_its_provenance() -> None:
    result = context_path("schema.fields[].value.is.boolean")
    assert result.error is None and result.info is not None
    assert result.info.root.path == "schema"
    assert result.info.field is not None and result.info.field.name == "boolean"
    assert result.info.field.source == "derived"

    generated = context_path("schema.fields[].value.generated.schema_validation")
    assert generated.info is not None and generated.info.field is not None
    assert generated.info.field.provider == "planning-file"


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("", "context.path.empty"),
        ("nope.x", "context.root.unknown"),
        ("schema.fields.value", "context.path.collection_invalid"),
        ("schema[].name", "context.path.collection_invalid"),
        ("schema.fields[].bogus", "context.path.field_unknown"),
        ("pack.inputs.naming_strategy.deeper", "context.path.named_map_key"),
    ],
)
def test_invalid_paths_have_stable_codes(path: str, code: str) -> None:
    result = context_path(path)
    assert result.info is None and result.error is not None
    assert result.error.code == code


@pytest.mark.parametrize(
    "path",
    [
        "schema.fields[].value.is.boolean",
        "schema.fields[].value.property.primitive.constraints.length.has_min",
        "schema.fields[].default.value_json",
        "schema.fields[].tags",
        "schema.fields[].explanations[].text",
        "schema.fields[].value.generated.all[].symbol",
        "file.dependency_groups.schema_validation[].is_self",
        "schema.invariants[].form.comparisons[].left.value_json",
    ],
)
def test_inspected_paths_are_the_paths_requirement_validation_accepts(path: str) -> None:
    assert context_path(path).info is not None
    validate_path(parse_path(path), InvocationEnvelope(subject="schema", scope="each"))


def test_two_level_invariant_groups_are_reachable_from_templates() -> None:
    result = context_path("schema.invariants[].form.groups[].comparisons[].left.field.camel")
    assert result.error is None, result.error


def test_example_sources_say_where_each_example_value_came_from() -> None:
    for tail in ("field", "origin", "rule"):
        result = context_path(f"schema.example_sources[].{tail}")
        assert result.error is None, result.error
