"""Shared field capabilities: find rules, policies and templates (S11, S12, S13)."""

import pytest

from dryv.author import AuthoringError, dryv
from dryv.author.find import CONTAINS, EQUAL
from dryv.author.modules.schema.capabilities import FieldFind, FieldPolicy, find
from dryv.author.modules.schema.fields import FieldInspection
from dryv.author.roles import FieldRole


def make() -> tuple[dryv.Group, dryv.Property[str], dryv.Property[str]]:
    group = dryv.Group("cap")
    name = group.property("Name", dryv.Property.string())
    client = group.property("ClientName", dryv.Property.string())
    return group, name, client


def test_factory_and_constructor_make_equal_rules() -> None:
    assert find(filter=(EQUAL, CONTAINS), sort=True, search=True) == FieldFind(
        (EQUAL, CONTAINS), True, True
    )


def test_calling_a_rule_changes_only_the_given_option() -> None:
    searchable = find(filter=(EQUAL, CONTAINS), sort=True, search=True)
    alias = searchable(sort=False)
    assert alias.sort is False and alias.search and alias.filter == searchable.filter
    assert searchable.sort is True


def test_field_find_accepts_a_rule() -> None:
    _, name, _ = make()
    rule = find(filter=(EQUAL,), sort=True)
    via_rule = dryv.Field(name).find(rule)
    via_keywords = dryv.Field(name).find(filter=(EQUAL,), sort=True)
    assert FieldInspection.find_operators(via_rule.spec) == FieldInspection.find_operators(
        via_keywords.spec
    )


def test_find_rule_rejects_extra_options_and_foreign_values() -> None:
    _, name, _ = make()
    with pytest.raises(AuthoringError):
        dryv.Field(name).find(find(sort=True), sort=True)  # type: ignore[call-overload]
    with pytest.raises(AuthoringError):
        dryv.Field(name).policy(find(sort=True))  # type: ignore[call-overload]


def test_field_policy_requires_a_side() -> None:
    with pytest.raises(AuthoringError):
        FieldPolicy()


def test_template_creates_fresh_fields_per_property() -> None:
    _, name, client = make()
    title = dryv.Field.template().find(find(sort=True)).roles(FieldRole.TITLE)
    first, second = title(name), title(client)
    assert first is not second and first.spec is not second.spec
    assert FieldInspection.role_words(first.spec) == (FieldRole.TITLE,)


def test_unbound_template_in_a_schema_is_rejected() -> None:
    group, _, _ = make()
    title = dryv.Field.template().roles(FieldRole.TITLE)
    with pytest.raises(AuthoringError):

        @group.schema("Bad")
        class Bad(dryv.Schema):
            heading = title


def test_presence_options_match_modifiers() -> None:
    _, name, _ = make()
    built = dryv.Field(name, optional=True, nullable=True)
    chained = dryv.Field(name).maybe()
    assert FieldInspection.optional_usage(built.spec) == FieldInspection.optional_usage(
        chained.spec
    )
    assert FieldInspection.nullable_usage(built.spec) == FieldInspection.nullable_usage(
        chained.spec
    )


def test_project_options_inherit_set_and_reset() -> None:
    _, name, _ = make()
    source = dryv.Field(name).optional().nullable()
    inherited = dryv.Field.project(source)
    reset = dryv.Field.project(source, optional=False, nullable=False)
    assert FieldInspection.optional_usage(inherited.spec)
    assert not FieldInspection.optional_usage(reset.spec)
    assert not FieldInspection.nullable_usage(reset.spec)
    assert reset.usage.optional is False and reset.usage.nullable is False
