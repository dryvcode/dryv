"""Public exports, typed construction and wiring added for the v3 authoring pass."""

from typing import cast

import pytest

from dryv.author import AuthoringError, dryv, http, policy, query
from dryv.author import find as find_module
from dryv.author.contracts import SchemaState
from dryv.author.modules.persistence.bindings import ParameterBinding, binding_row
from dryv.author.modules.persistence.query import Parameter


def test_facade_exports_the_reusable_behavior_settings_and_field_rules() -> None:
    names = (
        "Retry", "Timeout", "Cache", "Limit", "Once", "Waiting", "listener_input",
        "require_secret_free", "explain_operation", "daily_at", "policy_all_of",
        "policy_any_of", "find", "FieldFind", "FieldPolicy",
    )  # fmt: skip
    for name in names:
        assert name in dryv.__all__, name
        assert getattr(dryv, name) is getattr(__import__("dryv.author", fromlist=[name]), name)
    assert cast(object, query.AllOf) is not dryv.policy_all_of
    assert cast(object, query.AnyOf) is not dryv.policy_any_of
    assert policy.policy_all_of is dryv.policy_all_of


def test_find_is_the_operator_module_and_the_field_rule() -> None:
    assert find_module is dryv.find
    assert find_module.EQUAL is dryv.Filter.EQUAL
    rule = dryv.find(filter=[find_module.EQUAL], sort=True)
    assert isinstance(rule, dryv.FieldFind) and rule == dryv.FieldFind((find_module.EQUAL,), True)


def test_http_verbs_equal_the_factory_methods() -> None:
    for verb in ("get", "post", "put", "patch", "delete", "head", "options", "trace"):
        assert verb in http.__all__
        built = getattr(http, verb)("/things")
        assert isinstance(built, dryv.Http)
        assert built.raw.to_state() == getattr(dryv.http, verb)("/things").raw.to_state()


def test_nullable_keyword_builds_the_same_field_as_the_modifier() -> None:
    group = dryv.Group("nullable")
    text = group.property("Text", dryv.Property.string())

    @group.schema
    class Record(dryv.Schema):
        by_keyword = dryv.Field(text, nullable=True)
        by_modifier = dryv.Field(text).nullable()
        both = dryv.Field(text, optional=True, nullable=True)

    record = next(
        item.state
        for item in dryv.App("n").groups(group).snapshot().declarations
        if isinstance(item.state, SchemaState) and item.name == "Record"
    )
    fields = record.fields
    assert fields["by_keyword"].nullable is True and fields["by_keyword"].optional is not True
    assert fields["by_keyword"].nullable == fields["by_modifier"].nullable
    assert fields["both"].optional is True and fields["both"].nullable is True


def test_read_bindings_accept_a_named_policy_value_and_the_long_form() -> None:
    group = dryv.Group("binds")
    text = group.property("Text", dryv.Property.string())

    class Session(dryv.Context):
        account = dryv.slot(text)

    signed_in = group.policy("SignedIn", provides=Session, custom=True)
    parameter = dryv.Parameter(text)
    short = binding_row((parameter, signed_in.field(Session.account)))
    long = binding_row((parameter, signed_in, Session.account))
    assert isinstance(short, ParameterBinding) and short._source == long._source
    for bad in (
        (parameter,),
        (parameter, "account"),
        ("not a parameter", signed_in.field(Session.account)),
    ):
        with pytest.raises(AuthoringError):
            binding_row(bad)
    assert Parameter is dryv.Parameter


def test_identity_names_follow_the_declared_storage_with_either_facets_spelling() -> None:
    from dryv.author.modules.schema.derivation import identity_names

    group = dryv.Group("identities")
    text = group.property("Text", dryv.Property.string())

    @group.schema
    class Written(dryv.Schema):
        code = dryv.Field(text)
        facets = dryv.Storage("written", identity=(code,))

    @group.schema
    class Method(dryv.Schema):
        code = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.Storage:
            return dryv.Storage("method", identity=(cls.code,))

    @group.schema
    class Bare(dryv.Schema):
        code = dryv.Field(text)

    assert identity_names(Written) == identity_names(Method) == ("code",)
    with pytest.raises(AuthoringError, match="no identity"):
        identity_names(Bare)


def test_search_rule_and_class_body_storage_are_typed() -> None:
    from dryv.author import Field, Group, Property, Schema, find
    from dryv.author.find import CONTAINS, EQUAL
    from dryv.author.storage import Storage

    assert Schema.facets().storage is None
    group = Group("records")
    name = group.property("Name", Property.string())
    searchable = find(filter=(EQUAL, CONTAINS), sort=True, search=True)

    @group.schema
    class Record(Schema):
        display_name = Field(name).find(searchable)
        alias = Field(name).find(searchable(sort=False)).optional()
        facets = Storage("records", identity=(display_name,))

    record = next(
        item.state
        for item in dryv.App("app").groups(group).snapshot().declarations
        if isinstance(item.state, SchemaState) and item.name == "Record"
    )
    assert record.facets is not None and record.facets.storage is not None
    assert searchable.sort and not searchable(sort=False).sort
