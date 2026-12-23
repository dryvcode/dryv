from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.migrations.predicates import lookup_indexes


def _ir(*, soft_delete: bool) -> DryvIR:
    group = {"$ref": "#/groups/notes"}
    text = {"kind": "property", "$ref": "#/properties/primitives/notes.Text"}
    schema: dict[str, object] = {
        "group": group,
        "fields": {
            "owner": text,
            "title": text,
            "deletedAt": {
                "kind": "property",
                "$ref": "#/properties/temporal/notes.Removed",
                "nullable": True,
            },
        },
        "facets": {
            "storage": {
                "lookups": [{"by": ["owner"], "order": ["title"]}, {"by": ["owner"]}],
            }
        },
    }
    if soft_delete:
        schema["soft_delete"] = "deletedAt"
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "lookup-test",
            "info": {"title": "Lookup test", "version": "1"},
            "groups": {"notes": {}},
            "properties": {
                "primitives": {"notes.Text": {"group": group, "type": "string", "kind": "text"}},
                "temporal": {
                    "notes.Removed": {"group": group, "kind": "instant", "precision": "microsecond"}
                },
            },
            "schemas": {"notes.Note": schema},
        }
    )


def test_each_lookup_becomes_an_index_over_its_by_and_order_fields() -> None:
    indexes = lookup_indexes(_ir(soft_delete=False), "notes.Note", [])
    assert [index.columns for index in indexes] == [["owner", "title"], ["owner"]]
    assert all(not index.unique and index.where is None for index in indexes)


def test_a_lookup_covers_live_records_when_the_schema_soft_deletes() -> None:
    indexes = lookup_indexes(_ir(soft_delete=True), "notes.Note", [])
    assert all(index.where is not None and index.where.field == "deletedAt" for index in indexes)
    assert all(index.where is not None and index.where.is_null for index in indexes)


def test_a_lookup_already_served_by_an_index_adds_nothing() -> None:
    first = lookup_indexes(_ir(soft_delete=False), "notes.Note", [])
    assert lookup_indexes(_ir(soft_delete=False), "notes.Note", first) == []


def test_boolean_unique_index_retains_live_scope_and_rejects_non_boolean_columns() -> None:
    import pytest

    from dryv.engine.contracts.semantic import SchemaStorageIndex
    from dryv.engine.modules.generation.migrations.predicates import index_predicate

    data = _ir(soft_delete=True).model_dump(mode="json", by_alias=True, exclude_none=True)
    group = {"$ref": "#/groups/notes"}
    data["properties"]["primitives"]["Flag"] = {"type": "boolean", "group": group}
    data["schemas"]["notes.Note"]["fields"]["enabled"] = {
        "kind": "property",
        "$ref": "#/properties/primitives/Flag",
    }
    left = {"context": "value", "path": ["enabled"]}
    data["expressions"] = {
        "Live": {
            "group": group,
            "value": {
                "operator": "not-equal",
                "left": left,
                "right": {"value": False},
            },
        }
    }
    index = SchemaStorageIndex.model_validate(
        {"fields": ["title"], "unique": True, "where": {"$ref": "#/expressions/Live"}}
    )
    predicate = index_predicate(DryvIR.model_validate(data), "notes.Note", index)
    assert predicate is not None and predicate.boolean is False and predicate.negated
    assert predicate.additional[0].field == "deletedAt" and predicate.additional[0].is_null
    left["path"] = ["title"]
    with pytest.raises(ValueError, match="boolean field"):
        index_predicate(DryvIR.model_validate(data), "notes.Note", index)


def test_seek_order_breaks_ties_without_changing_declared_order() -> None:
    from dryv.engine.contracts.semantic.definitions.schema_storage import SchemaStorageLookup
    from dryv.engine.modules.generation.context.projection.schema_storage import lookup_seek_order

    lookup = SchemaStorageLookup(by=["owner"], order=["title", "revision"])
    assert lookup_seek_order(lookup, ("owner", "id", "revision")) == ("title", "revision", "id")
    assert lookup.order == ["title", "revision"]
    assert lookup_seek_order(SchemaStorageLookup(by=["owner"]), ("owner", "id")) == ("id",)
    assert lookup_seek_order(lookup, None) == ()
