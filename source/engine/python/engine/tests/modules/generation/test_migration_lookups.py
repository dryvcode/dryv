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
