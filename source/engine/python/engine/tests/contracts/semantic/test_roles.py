from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import Failure, GroupRef
from dryv.engine.contracts.semantic.composition.theme import Theme
from dryv.engine.contracts.semantic.foundation.roles import FAILURE_ROLES, SCHEMA_ROLES

GROUP = GroupRef(ref="#/groups/test")


def test_a_concept_keeps_its_roles_sorted() -> None:
    failure = Failure(group=GROUP, code="gone", roles=["missing", "denied"])
    assert failure.roles == ["denied", "missing"]


def test_a_role_from_another_concept_is_refused() -> None:
    with pytest.raises(ValidationError, match="unknown role entity"):
        Failure(group=GROUP, code="gone", roles=["entity"])


def test_roles_are_unique_and_never_empty() -> None:
    with pytest.raises(ValidationError, match="unique"):
        Failure(group=GROUP, code="gone", roles=["missing", "missing"])
    with pytest.raises(ValidationError, match="omitted when empty"):
        Failure(group=GROUP, code="gone", roles=[])


def test_the_role_sets_name_each_concept_words() -> None:
    assert "validation" in FAILURE_ROLES and "entity" in SCHEMA_ROLES
    assert "entity" not in FAILURE_ROLES


def test_a_theme_has_its_own_roles_map_and_no_role_words() -> None:
    assert "roles" in Theme.model_fields
    assert not hasattr(Theme, "role_words")


def test_cost_words_replace_through_a_base_and_never_combine() -> None:
    from dryv.engine.contracts.semantic.foundation.roles import merge_roles

    assert merge_roles(["costly", "list"], ["cheap"]) == ["cheap", "list"]
    assert merge_roles(["costly"], ["detail"]) == ["costly", "detail"]
    from dryv.engine.contracts.semantic.definitions.queries import Query

    assert "cheap" in Query.role_words and "costly" in Query.role_words
    with pytest.raises(ValueError, match="cheap or costly"):
        Query.validate_roles(["cheap", "costly"])
