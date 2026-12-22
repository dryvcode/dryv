"""T01-T03: keys given to Storage resolve on the finished schema; lookups stay intent only."""

from typing import Any

import pytest

from dryv.author import dryv
from dryv.author.contracts import SchemaState


def _storage(app: dryv.App, name: str):  # type: ignore[no-untyped-def]
    state = next(item.state for item in app.snapshot().declarations if item.name == name)
    assert isinstance(state, SchemaState) and state.facets is not None
    return state.facets.storage


def test_class_body_identity_keeps_order() -> None:
    group = dryv.Group("keys_t01")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Forward")
    class Forward(dryv.Schema):
        project_id = dryv.Field(text)
        position = dryv.Field(text)
        facets = dryv.Storage("roots", identity=(project_id, position))

    @group.schema("Backward")
    class Backward(dryv.Schema):
        project_id = dryv.Field(text)
        position = dryv.Field(text)
        facets = dryv.Storage("roots_back", identity=(position, project_id))

    @group.schema("Root", abstract=True)
    class Root(dryv.Schema):
        project_id = dryv.Field(text)

    @group.schema("Inherited")
    class Inherited(Root):
        position = dryv.Field(text)
        facets = dryv.Storage("inherited", identity=(Root.project_id, position))

    app = dryv.App("t01").groups(group)
    forward, backward = _storage(app, "Forward"), _storage(app, "Backward")
    assert forward is not None and backward is not None
    assert forward.primary_key == ("project_id", "position")
    assert backward.primary_key == ("position", "project_id")
    inherited = _storage(app, "Inherited")
    assert inherited is not None and inherited.primary_key == forward.primary_key


def test_class_body_keys_reject_missing_foreign_and_repeated_parts() -> None:
    group = dryv.Group("keys_t01_bad")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Other")
    class Other(dryv.Schema):
        code = dryv.Field(text)

    with pytest.raises(dryv.AuthoringError):

        @group.schema("Repeated")
        class Repeated(dryv.Schema):
            a = dryv.Field(text)

            @classmethod
            def facets(cls) -> Any:
                return dryv.Storage("r", identity=(cls.a, cls.a))

        dryv.App("rep").groups(group).snapshot()

    group2 = dryv.Group("keys_t01_foreign")
    text2 = group2.property("Text", dryv.Property.string())
    with pytest.raises(dryv.AuthoringError):

        @group2.schema("Foreign")
        class Foreign(dryv.Schema):
            a = dryv.Field(text2)

            @classmethod
            def facets(cls) -> Any:
                return dryv.Storage("f", identity=(Other.code,))

        dryv.App("foreign").groups(group2).snapshot()


def test_compact_storage_matches_builder() -> None:
    group = dryv.Group("keys_t02")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Sessions")
    class Sessions(dryv.Schema):
        id = dryv.Field(text)
        token_hash = dryv.Field(text)
        account_id = dryv.Field(text)
        last_active_at = dryv.Field(text)
        expires_at = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.Storage:
            return dryv.Storage(
                "sessions",
                identity=(cls.id,),
                unique=((cls.token_hash,),),
                indexes=((cls.account_id, cls.last_active_at), (cls.expires_at,)),
            )

    @group.schema("Built")
    class Built(dryv.Schema):
        id = dryv.Field(text)
        token_hash = dryv.Field(text)
        account_id = dryv.Field(text)
        last_active_at = dryv.Field(text)
        expires_at = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("sessions")
                .identity(cls.id)
                .unique(cls.token_hash)
                .index(cls.account_id, cls.last_active_at)
                .index(cls.expires_at)
            )

    app = dryv.App("t02").groups(group)
    compact, built = _storage(app, "Sessions"), _storage(app, "Built")
    assert compact is not None and built is not None
    assert compact == built


def test_lookup_is_intent_and_rejects_foreign_fields() -> None:
    group = dryv.Group("keys_t03")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Other")
    class Other(dryv.Schema):
        code = dryv.Field(text)

    @group.schema("Account")
    class Account(dryv.Schema):
        id = dryv.Field(text)
        account_id = dryv.Field(text)
        created_at = dryv.Field(text)
        last_active_at = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("accounts")
                .identity(cls.id)
                .index(cls.account_id, cls.last_active_at)
                .lookup(by=cls.account_id, order=(cls.created_at, cls.id))
            )

    storage = _storage(dryv.App("t03").groups(group), "Account")
    assert storage is not None and storage.lookups is not None
    assert storage.lookups[0].by == ("account_id",)
    assert storage.lookups[0].order == ("created_at", "id")
    assert storage.indexes is not None and len(storage.indexes) == 1
    with pytest.raises(dryv.AuthoringError):
        dryv.Storage("x").identity(Account.id).lookup(by=Other.code)
