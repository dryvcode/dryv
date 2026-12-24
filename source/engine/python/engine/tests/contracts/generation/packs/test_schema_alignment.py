from __future__ import annotations

import json

from dryv.engine.contracts.generation.packs import PackInfo
from dryv.engine.contracts.generation.packs.document import PackCapabilities
from dryv.engine.contracts.generation.usage import DryvUsage
from tests.support.paths import SCHEMAS_ROOT


def _schema(name: str) -> dict[str, object]:
    value = json.loads((SCHEMAS_ROOT / name).read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def test_usage_schema_matches_the_closed_runtime_contract() -> None:
    schema = _schema("dryv.schema.json")
    properties = schema["properties"]
    assert isinstance(properties, dict)
    assert set(properties) == set(DryvUsage.model_fields)
    assert schema["additionalProperties"] is False


def test_pack_schema_matches_task_01_top_level_contract() -> None:
    schema = _schema("dryv.pack.schema.json")
    properties = schema["properties"]
    assert isinstance(properties, dict)

    assert set(properties) == {
        "capabilities",
        "migrations",
        "version",
        "key",
        "source",
        "info",
        "plugins",
        "layout",
        "package",
        "dependencies",
        "choose",
        "selections",
        "templates",
        "inputs",
        "provides",
        "needs",
        "actions",
    }
    assert "contexts" not in properties
    assert "artifacts" not in properties


def test_pack_info_schema_matches_runtime_fields_and_engine_syntax() -> None:
    definitions = _schema("dryv.pack.schema.json")["$defs"]
    assert isinstance(definitions, dict)
    properties = definitions["info"]["properties"]
    assert set(properties) == set(PackInfo.model_fields)
    runtime = PackInfo.model_json_schema()["properties"]
    assert properties["engine"]["pattern"] == runtime["engine"]["anyOf"][0]["pattern"]
    assert properties["lifecycle"]["enum"] == runtime["lifecycle"]["anyOf"][0]["enum"]


def test_pack_schema_scope_and_input_types_match_runtime_contract() -> None:
    schema = _schema("dryv.pack.schema.json")
    definitions = schema["$defs"]
    assert isinstance(definitions, dict)

    scope = definitions["scope"]
    assert isinstance(scope, dict)
    assert scope["enum"] == ["each", "all", "collects.scope", "collects.feature", "collects.group"]

    declaration = definitions["packInputDeclaration"]
    assert isinstance(declaration, dict)
    properties = declaration["properties"]
    assert isinstance(properties, dict)
    type_schema = properties["type"]
    assert isinstance(type_schema, dict)
    assert type_schema["enum"] == [
        "string",
        "number",
        "boolean",
        "string[]",
        "number[]",
        "boolean[]",
    ]
    assert definitions["contextKey"] == {
        "type": "string",
        "pattern": "^[a-z][a-z0-9_]*$",
    }
    top_level_properties = schema["properties"]
    assert isinstance(top_level_properties, dict)
    inputs = top_level_properties["inputs"]
    assert isinstance(inputs, dict)
    assert inputs["propertyNames"] == {"$ref": "#/$defs/contextKey"}


def test_usage_schema_uses_inputs_not_options_or_bindings() -> None:
    schema = _schema("dryv.schema.json")
    definitions = schema["$defs"]
    assert isinstance(definitions, dict)
    activation = definitions["activation"]
    assert isinstance(activation, dict)
    properties = activation["properties"]
    assert isinstance(properties, dict)

    assert "inputs" in properties
    assert "options" not in properties
    assert "bindings" not in properties


def test_usage_schema_has_reusable_actions_and_destination_selections() -> None:
    schema = _schema("dryv.schema.json")
    properties = schema["properties"]
    definitions = schema["$defs"]
    assert isinstance(properties, dict)
    assert isinstance(definitions, dict)
    assert properties["actions"] == {"$ref": "#/$defs/actions"}
    destination = properties["destinations"]
    assert isinstance(destination, dict)
    code = destination["patternProperties"]["^[A-Za-z][A-Za-z0-9_-]*$"]
    selections = code["allOf"][1]["properties"]["actions"]
    assert selections["type"] == "array"
    assert selections["items"] == {"$ref": "#/$defs/usageActionRef"}
    assert "actionOverrides" not in definitions


def test_action_schemas_expose_pinned_and_any_dependency_forms() -> None:
    for filename in ("dryv.pack.schema.json", "dryv.schema.json"):
        definitions = _schema(filename)["$defs"]
        assert isinstance(definitions, dict)
        dependency_arg = definitions["dependencyArg"]
        assert isinstance(dependency_arg, dict)
        variants = dependency_arg["oneOf"]
        assert isinstance(variants, list)
        assert any(
            isinstance(variant, dict) and variant.get("required") == ["pinned", "any"]
            for variant in variants
        )


def test_pack_schema_slot_names_match_the_catalogue() -> None:
    from typing import get_args

    from dryv.engine.contracts.generation.packs import SlotName

    definitions = _schema("dryv.pack.schema.json")["$defs"]
    assert isinstance(definitions, dict)
    slot = definitions["slotName"]
    assert isinstance(slot, dict)
    assert slot["enum"] == list(get_args(SlotName))


def test_application_store_checkpoint_editor_fields_match_runtime() -> None:
    usage = _schema("dryv.schema.json")
    properties = usage["properties"]
    assert isinstance(properties, dict)
    assert {"applications", "stores", "checkpoints", "migrations"} <= properties.keys()
    definitions = usage["$defs"]
    assert isinstance(definitions, dict)
    selection = definitions["BuildSelection"]
    assert isinstance(selection, dict)
    fields = selection["properties"]
    assert isinstance(fields, dict)
    assert set(fields) == {"apps", "packs", "stores", "with_dependencies"}
    capabilities = _schema("dryv.pack.schema.json")["$defs"]
    assert isinstance(capabilities, dict)
    declaration = capabilities["PackCapabilities"]
    assert isinstance(declaration, dict)
    flags = declaration["properties"]
    assert isinstance(flags, dict)
    assert set(flags) == set(PackCapabilities.model_fields)
    assert flags["shared_http_types"] == flags["http_types"] == flags["execution"]
    assert set(flags) == {
        "rpc_executor",
        "strict_schema_get",
        "extension_inputs",
        "shared_http_types",
        "http_types",
        "execution",
        "extensions",
        "backend",
        "persistence",
        "stores",
        "references",
        "partitioning",
        "transaction_queries",
        "transaction_data_steps",
        "security",
    }


def test_security_and_output_declarations_follow_pack_contract() -> None:
    from dryv.engine.contracts.generation.packs import DryvPack

    definitions = _schema("dryv.pack.schema.json")["$defs"]
    assert isinstance(definitions, dict)
    runtime = DryvPack.model_json_schema()["$defs"]
    assert (
        definitions["BackendCapabilities"]["properties"]["queries"]
        == runtime["BackendCapabilities"]["properties"]["queries"]
    )
    assert (
        definitions["PackCapabilities"]["properties"]["security"]["items"]
        == runtime["PackCapabilities"]["properties"]["security"]["items"]
    )
    assert "not" not in definitions["output"]
