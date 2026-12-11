from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.packs import Selection


@pytest.mark.parametrize(
    "subject",
    [
        "property.primitive",
        "property.enum",
        "property.composite",
        "property.literal",
        "property.union",
        "property.record",
        "property.tuple",
        "property.generic",
        "property.temporal",
        "schema",
        "expression",
        "policy",
        "failure",
        "event",
        "operation",
        "view",
        "view.part",
        "workflow",
        "surface",
    ],
)
def test_all_locked_subjects_are_selectable(subject: str) -> None:
    selection = Selection.model_validate({"subject": subject, "scope": "each"})
    assert selection.subject == subject


@pytest.mark.parametrize("subject", ["application", "group", "feature"])
def test_structural_subjects_are_not_selectable(subject: str) -> None:
    with pytest.raises(ValidationError):
        Selection.model_validate({"subject": subject, "scope": "each"})


@pytest.mark.parametrize("scope", ["each", "all", "collects.feature", "collects.group"])
def test_locked_scopes_are_supported(scope: str) -> None:
    selection = Selection.model_validate({"subject": "schema", "scope": scope})
    assert selection.scope == scope


def test_filter_supports_typed_all_any_not() -> None:
    selection = Selection.model_validate(
        {
            "subject": "operation",
            "filter": {
                "all": {"facet": "http", "tags": ["public", "stable"]},
                "any": {"role": ["create", "list"]},
                "not": {"tags": ["deprecated"]},
            },
            "scope": "each",
        }
    )
    assert selection.filter is not None
    assert selection.filter.not_ is not None
    assert selection.filter.not_.tags == ["deprecated"]


def test_schema_filter_rejects_operation_role() -> None:
    with pytest.raises(ValidationError, match="schema selections"):
        Selection.model_validate(
            {
                "subject": "schema",
                "filter": {"all": {"role": "create"}},
                "scope": "each",
            }
        )


def test_non_special_subject_rejects_role_facet_and_kind() -> None:
    for classifier in ({"role": "create"}, {"facet": "http"}, {"kind": "web"}):
        with pytest.raises(ValidationError, match="do not support"):
            Selection.model_validate(
                {
                    "subject": "event",
                    "filter": {"all": classifier},
                    "scope": "each",
                }
            )


def test_surface_allows_kind_but_not_role_or_facet() -> None:
    selection = Selection.model_validate(
        {
            "subject": "surface",
            "filter": {"all": {"kind": ["web", "mobile"]}},
            "scope": "each",
        }
    )
    assert selection.filter is not None

    with pytest.raises(ValidationError, match="do not support facet"):
        Selection.model_validate(
            {
                "subject": "surface",
                "filter": {"all": {"facet": "http"}},
                "scope": "each",
            }
        )


def test_filter_does_not_accept_arbitrary_paths_or_operators() -> None:
    with pytest.raises(ValidationError):
        Selection.model_validate(
            {
                "subject": "schema",
                "filter": {"all": {"path": "fields", "operator": "exists"}},
                "scope": "each",
            }
        )


def test_removed_selection_fields_are_rejected() -> None:
    for removed_key in (
        "from",
        "mode",
        "where",
        "include",
        "exclude",
        "minMatches",
        "maxMatches",
    ):
        value = {"subject": "schema", "scope": "each", removed_key: None}
        with pytest.raises(ValidationError):
            Selection.model_validate(value)
