from __future__ import annotations

import json

from dryv.engine.contracts.semantic import (
    CanonicalValue,
    DryvIR,
    Group,
    GroupRef,
    Info,
    LiteralProperty,
    Properties,
    Schema,
    SchemaField,
    StringProperty,
    TemporalProperty,
)
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from dryv.engine.modules.semantic.serialization import (
    semantic_ir_digest,
    serialize_ir_json,
    serialize_ir_jsonl,
    serialize_ir_yaml,
)


def _document() -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="portable",
        info=Info(title="Portable IR", version="1"),
        groups={"core": Group(description="Core")},
        properties=Properties(
            primitives={
                "Id": StringProperty(
                    group=GroupRef(ref="#/groups/core"), kind="format", format="uuid"
                )
            },
            literals={
                "Enabled": LiteralProperty(group=GroupRef(ref="#/groups/core"), value="enabled")
            },
            temporal={
                "CreatedAt": TemporalProperty(
                    group=GroupRef(ref="#/groups/core"), kind="instant", precision="millisecond"
                )
            },
        ),
    )


def test_runtime_ir_serializations_round_trip_to_same_canonical_document() -> None:
    original = _document()
    loaded = (
        loads(serialize_ir_json(original), format=DocumentFormat.JSON),
        loads(serialize_ir_yaml(original), format=DocumentFormat.YAML),
        loads(serialize_ir_jsonl(original), format=DocumentFormat.JSONL),
    )

    assert all(isinstance(document, DryvIR) for document in loaded)
    assert all(document == original for document in loaded)
    assert {
        semantic_ir_digest(document) for document in loaded if isinstance(document, DryvIR)
    } == {semantic_ir_digest(original)}


def test_runtime_ir_jsonl_contains_all_property_registry_records() -> None:
    records = [json.loads(line) for line in serialize_ir_jsonl(_document()).splitlines()]

    assert records[0] == {"key": "portable", "kind": "document", "version": "dryv.ir/v1alpha1"}
    assert records[1]["kind"] == "info"
    assert records[2]["kind"] == "group"
    assert records[2]["name"] == "core"
    assert records[3]["kind"] == "property-primitive"
    assert records[3]["name"] == "Id"
    assert records[4]["kind"] == "property-literal"
    assert records[4]["name"] == "Enabled"
    assert records[5]["kind"] == "property-temporal"
    assert records[5]["name"] == "CreatedAt"
    assert all("session_id" not in record for record in records)
    assert all("type" not in record for record in records)


def test_operation_owned_exposure_stays_inside_operation_jsonl_record() -> None:
    document = DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "owned-exposure",
            "info": {"title": "Owned exposure", "version": "1"},
            "schemas": {"User": {"group": {"$ref": "#/groups/default"}}},
            "operations": {
                "ListUsers": {
                    "group": {"$ref": "#/groups/default"},
                    "output": {"value": {"$ref": "#/schemas/User"}},
                    "facets": {
                        "http": {
                            "method": "GET",
                            "path": "/users",
                            "outputs": [
                                {
                                    "port": {
                                        "$ref": "#/operations/ListUsers",
                                        "direction": "output",
                                    },
                                    "response": {"status": 200},
                                }
                            ],
                        }
                    },
                }
            },
            "groups": {"default": {"description": "Default owning group"}},
        }
    )

    records = [json.loads(line) for line in serialize_ir_jsonl(document).splitlines()]
    operation = next(record for record in records if record.get("kind") == "operation")

    assert operation["name"] == "ListUsers"
    assert operation["value"]["facets"]["http"]["path"] == "/users"
    assert not any(record.get("kind") == "exposure" for record in records)


def test_serialization_distinguishes_missing_default_from_explicit_null() -> None:
    document = DryvIR(
        groups={"core": Group(description="Core")},
        version="dryv.ir/v1alpha1",
        key="defaults",
        info=Info(title="Defaults", version="1"),
        properties=Properties(
            primitives={"Text": StringProperty(group=GroupRef(ref="#/groups/core"), kind="text")}
        ),
        schemas={
            "Example": Schema(
                group=GroupRef(ref="#/groups/core"),
                fields={
                    "missing": SchemaField(
                        kind="property",
                        ref="#/properties/primitives/Text",
                        optional=True,
                        nullable=True,
                    ),
                    "explicitNull": SchemaField(
                        kind="property",
                        ref="#/properties/primitives/Text",
                        optional=True,
                        nullable=True,
                        default=CanonicalValue(root=None),
                    ),
                },
            )
        },
    )

    serialized = serialize_ir_json(document)
    payload = json.loads(serialized)
    fields = payload["schemas"]["Example"]["fields"]
    assert "default" not in fields["missing"]
    assert fields["explicitNull"]["default"] is None
    assert fields["missing"]["optional"] is True
    assert fields["missing"]["nullable"] is True

    loaded = loads(serialized, format=DocumentFormat.JSON)
    assert isinstance(loaded, DryvIR)
    default = loaded.schemas["Example"].fields["explicitNull"].default
    assert isinstance(default, CanonicalValue)
    assert default.root is None
