from __future__ import annotations

from dryv.engine.contracts.generation.packs import SelectionSubject
from dryv.engine.modules.generation.context import (
    METADATA_ROOTS,
    SUBJECT_CONTEXT_BY_SUBJECT,
    SUBJECT_CONTEXTS,
)

_EXPECTED_ROOTS: dict[SelectionSubject, tuple[str, str]] = {
    "property.primitive": ("property.primitive", "properties.primitives"),
    "property.enum": ("property.enum", "properties.enums"),
    "property.composite": ("property.composite", "properties.composites"),
    "property.literal": ("property.literal", "properties.literals"),
    "property.union": ("property.union", "properties.unions"),
    "property.record": ("property.record", "properties.records"),
    "property.tuple": ("property.tuple", "properties.tuples"),
    "property.generic": ("property.generic", "properties.generics"),
    "property.temporal": ("property.temporal", "properties.temporal"),
    "schema": ("schema", "schemas"),
    "expression": ("expression", "expressions"),
    "policy": ("policy", "policies"),
    "failure": ("failure", "failures"),
    "event": ("event", "events"),
    "operation": ("operation", "operations"),
    "view": ("view", "views"),
    "view.part": ("view.part", "views.parts"),
    "workflow": ("workflow", "workflows"),
    "surface": ("surface", "surfaces"),
}


def test_all_19_selectable_subjects_are_registered_with_exact_roots() -> None:
    assert len(SUBJECT_CONTEXTS) == 19
    assert set(SUBJECT_CONTEXT_BY_SUBJECT) == set(_EXPECTED_ROOTS)

    for subject, roots in _EXPECTED_ROOTS.items():
        definition = SUBJECT_CONTEXT_BY_SUBJECT[subject]
        assert definition.singular_root.dotted == roots[0]
        assert definition.plural_root.dotted == roots[1]


def test_view_part_uses_nested_canonical_roots() -> None:
    definition = SUBJECT_CONTEXT_BY_SUBJECT["view.part"]

    assert definition.singular_root.segments == ("view", "part")
    assert definition.plural_root.segments == ("views", "parts")


def test_structural_metadata_is_not_selectable() -> None:
    assert "application" not in SUBJECT_CONTEXT_BY_SUBJECT
    assert "group" not in SUBJECT_CONTEXT_BY_SUBJECT
    assert "feature" not in SUBJECT_CONTEXT_BY_SUBJECT

    roots = {definition.root.dotted for definition in METADATA_ROOTS}
    assert {"application", "group", "feature", "pack", "file"} <= roots


def test_scope_and_collector_compatibility_is_explicit() -> None:
    schema = SUBJECT_CONTEXT_BY_SUBJECT["schema"]
    surface = SUBJECT_CONTEXT_BY_SUBJECT["surface"]

    assert schema.allowed_scopes == (
        "each",
        "all",
        "collects.scope",
        "collects.feature",
        "collects.group",
    )
    assert schema.collectors == ("group", "feature", "scope")
    assert surface.allowed_scopes == ("each", "all", "collects.group")
    assert surface.collectors == ("group",)


def test_filter_classifier_vocabulary_is_shared_with_task_01() -> None:
    assert SUBJECT_CONTEXT_BY_SUBJECT["property.enum"].filter_classifiers == ("tags",)
    assert SUBJECT_CONTEXT_BY_SUBJECT["schema"].filter_classifiers == (
        "tags",
        "role",
        "facet",
    )
    assert SUBJECT_CONTEXT_BY_SUBJECT["operation"].filter_classifiers == (
        "tags",
        "role",
        "facet",
    )
    assert SUBJECT_CONTEXT_BY_SUBJECT["surface"].filter_classifiers == ("tags", "kind")
