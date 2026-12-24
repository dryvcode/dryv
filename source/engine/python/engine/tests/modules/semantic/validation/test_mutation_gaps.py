"""Create fills system columns, updates can increment, arrays can be written, and handles can select."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_G = {"$ref": "#/groups/notes"}
_ITEM = {"$ref": "#/schemas/notes.Note"}


def _prop(name: str, section: str = "primitives") -> str:
    return f"#/properties/{section}/notes.{name}"


def _port(op: str, field: str) -> dict[str, Any]:
    return {"$ref": f"#/operations/notes.{op}", "direction": "input", "field": field}


def _selector(field: str, op: str) -> dict[str, Any]:
    return {
        "field": {**_ITEM, "field": field},
        "value": {"kind": "input", "port": _port(op, field)},
    }


def _raw() -> dict[str, Any]:
    failure = {"$ref": "#/failures/notes.Missing"}
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "mutation-gaps",
        "info": {"title": "Mutation gaps", "version": "1"},
        "groups": {"notes": {}},
        "properties": {
            "primitives": {
                "notes.Id": {"group": _G, "type": "string", "kind": "format", "format": "uuid"},
                "notes.Handle": {"group": _G, "type": "string", "kind": "text"},
                "notes.Title": {"group": _G, "type": "string", "kind": "text"},
                "notes.Tag": {"group": _G, "type": "string", "kind": "text"},
                "notes.Revision": {"group": _G, "type": "number", "kind": "integer"},
            },
            "temporal": {
                "notes.Instant": {"group": _G, "kind": "instant", "precision": "millisecond"}
            },
        },
        "failures": {"notes.Missing": {"group": _G, "code": "missing"}},
        "schemas": {
            "notes.Note": {
                "group": _G,
                "fields": {
                    "id": {"kind": "property", "$ref": _prop("Id"), "mutation": "system"},
                    "handle": {"kind": "property", "$ref": _prop("Handle")},
                    "title": {"kind": "property", "$ref": _prop("Title")},
                    "tags": {"kind": "property", "$ref": _prop("Tag"), "array": {}},
                    "revision": {
                        "kind": "property",
                        "$ref": _prop("Revision"),
                        "mutation": "system",
                        "default": 1,
                    },
                    "createdAt": {
                        "kind": "property",
                        "$ref": _prop("Instant", "temporal"),
                        "mutation": "system",
                    },
                },
                "facets": {
                    "storage": {
                        "name": "notes",
                        "primary_key": ["id"],
                        "indexes": [{"fields": ["handle"], "unique": True}],
                    }
                },
            },
            "notes.NoteRead": {
                "group": _G,
                "projection": {
                    "source": _ITEM,
                    "purpose": "read",
                    "fields": {"id": {"source_field": "id"}},
                },
            },
        },
        "operations": {
            "notes.Create": {
                "group": _G,
                "role": "create",
                "input": {
                    "fields": [
                        {"name": "handle", "value": {"$ref": _prop("Handle")}},
                        {"name": "title", "value": {"$ref": _prop("Title")}},
                    ]
                },
                "mutation": {
                    "kind": "create",
                    "target": _ITEM,
                    "set": [
                        {
                            "field": {**_ITEM, "field": "handle"},
                            "value": {"kind": "input", "port": _port("Create", "handle")},
                        },
                        {
                            "field": {**_ITEM, "field": "title"},
                            "value": {"kind": "input", "port": _port("Create", "title")},
                        },
                        {
                            "field": {**_ITEM, "field": "tags"},
                            "value": {"kind": "literal", "value": ["draft"]},
                        },
                    ],
                },
            },
            "notes.Rename": {
                "group": _G,
                "role": "update",
                "failures": [failure],
                "input": {
                    "fields": [
                        {"name": "handle", "value": {"$ref": _prop("Handle")}},
                        {"name": "title", "value": {"$ref": _prop("Title")}},
                    ]
                },
                "mutation": {
                    "kind": "update",
                    "target": _ITEM,
                    "missing": failure,
                    "select": [_selector("handle", "Rename")],
                    "set": [
                        {
                            "field": {**_ITEM, "field": "title"},
                            "value": {"kind": "input", "port": _port("Rename", "title")},
                        },
                        {
                            "field": {**_ITEM, "field": "revision"},
                            "value": {"kind": "increment", "by": 1},
                        },
                    ],
                },
            },
        },
    }


def _codes(raw: dict[str, Any]) -> list[tuple[str, str]]:
    result = validate_runtime_ir(DryvIR.model_validate(raw))
    return [(item.code, item.message) for item in result.diagnostics if item.severity == "error"]


def test_a_create_needs_no_assignment_for_system_columns_it_can_fill() -> None:
    errors = [item for item in _codes(_raw()) if "mutation" in item[1] or "create" in item[1]]
    assert errors == []
    ir = DryvIR.model_validate(_raw())
    plan = persistence_plan(ir, "notes.Create", ir.operations["notes.Create"])
    assert plan.write is not None
    fills = {item.field: item.source.kind for item in plan.write.set}
    assert fills["id"] == "uuid" and fills["createdAt"] == "now" and fills["revision"] == "default"
    assert fills["handle"] == "input" and fills["tags"] == "literal"


def test_a_system_column_with_nothing_to_fill_it_must_still_be_assigned() -> None:
    raw = _raw()
    del raw["schemas"]["notes.Note"]["fields"]["revision"]["default"]
    assert any("create must assign" in message for _, message in _codes(raw))


def test_an_update_can_increment_an_integer_field() -> None:
    assert _codes(_raw()) == []
    ir = DryvIR.model_validate(_raw())
    plan = persistence_plan(ir, "notes.Rename", ir.operations["notes.Rename"])
    assert plan.write is not None
    [step] = [item for item in plan.write.set if item.field == "revision"]
    assert step.source.kind == "increment"
    assert step.source.value is not None and step.source.value.root == 1


def test_an_increment_is_refused_on_create_and_on_a_non_integer_field() -> None:
    raw = deepcopy(_raw())
    raw["operations"]["notes.Create"]["mutation"]["set"].append(
        {"field": {**_ITEM, "field": "revision"}, "value": {"kind": "increment", "by": 1}}
    )
    assert any("increment can only be assigned in an update" in m for _, m in _codes(raw))
    raw = deepcopy(_raw())
    raw["operations"]["notes.Rename"]["mutation"]["set"][0]["value"] = {"kind": "increment"}
    assert any("integer" in m for _, m in _codes(raw))


def test_array_fields_can_be_written_with_an_array_literal() -> None:
    assert _codes(_raw()) == []
    raw = _raw()
    raw["operations"]["notes.Create"]["mutation"]["set"][2]["value"] = {
        "kind": "literal",
        "value": [7],
    }
    assert any("literal does not satisfy" in m for _, m in _codes(raw))


def test_an_update_can_select_the_row_by_a_unique_handle_instead_of_the_key() -> None:
    # `handle` is a unique index, not the primary key: the selector is accepted.
    assert _codes(_raw()) == []
    raw = _raw()
    del raw["schemas"]["notes.Note"]["facets"]["storage"]["indexes"]
    assert any("selector must constrain a unique key" in m for _, m in _codes(raw))


def test_an_array_field_can_declare_a_literal_default() -> None:
    raw = _raw()
    raw["schemas"]["notes.Note"]["fields"]["tags"]["default"] = ["draft", "new"]
    assert _codes(raw) == []
    raw["schemas"]["notes.Note"]["fields"]["tags"]["default"] = "draft"
    assert any("default" in message for _, message in _codes(raw))


def test_unique_failures_only_follow_assignments_that_can_change_the_key() -> None:
    raw = _raw()
    conflict = {"$ref": "#/failures/notes.Taken"}
    raw["failures"]["notes.Taken"] = {"group": _G, "code": "taken"}
    schema = raw["schemas"]["notes.Note"]
    schema["unique"] = [{"fields": ["handle"], "failure": conflict}]
    raw["operations"]["notes.Create"]["failures"] = [conflict]
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    create = persistence_plan(ir, "notes.Create", ir.operations["notes.Create"])
    patch = persistence_plan(ir, "notes.Rename", ir.operations["notes.Rename"])
    assert [f.failure.ref for f in create.failures] == [conflict["$ref"]]
    assert patch.failures == []
    schema["unique"][0]["fields"] = ["handle", "title"]
    assert any("notes.Taken" in message for _, message in _codes(raw))


def test_successful_missing_write_is_explicit_and_has_no_required_row() -> None:
    raw = _raw()
    mutation = raw["operations"]["notes.Rename"]["mutation"]
    del mutation["missing"]
    assert any("missing-result" in message for _, message in _codes(raw))
    mutation["on_missing"] = "succeed"
    assert _codes(raw) == []
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "notes.Rename", ir.operations["notes.Rename"])
    assert plan.write and plan.write.on_missing == "succeed" and not plan.write.missing


def test_conflict_action_requires_explicit_primary_key_and_only_updates_authored_values() -> None:
    raw = _raw()
    create = raw["operations"]["notes.Create"]
    create["mutation"]["on_conflict"] = "update"
    assert any("whole primary key" in message for _, message in _codes(raw))
    raw["schemas"]["notes.Note"]["facets"]["storage"]["primary_key"] = ["handle"]
    ir = DryvIR.model_validate(raw)
    plan = persistence_plan(ir, "notes.Create", ir.operations["notes.Create"])
    assert plan.write and plan.write.conflict_key == ["handle"]
    assert plan.write.conflict_updates == ["title", "tags"]
    assert plan.write.on_conflict == "update"
