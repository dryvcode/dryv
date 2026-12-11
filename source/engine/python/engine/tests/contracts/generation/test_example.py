from __future__ import annotations

from typing import Any, cast

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.example import DryvExample, ExampleMaterializationError


def _example() -> dict[str, Any]:
    return {
        "version": "dryv.example/v1alpha1",
        "sources": {
            "authoring": {"main": {"type": "ir", "path": "dryv.ir.yaml"}},
            "packs": {"local": {"path": "packs"}},
        },
        "actions": {
            "format": {
                "stage": "files",
                "extensions": [".ts"],
                "commands": [{"run": ["bun", "x", "prettier", "--write", "$(files)"]}],
            }
        },
        "destinations": {
            "ir": {"main": {"path": "dryv/ir"}},
            "backend": {
                "path": "apps/backend",
                "actions": [{"$ref": "#/actions/format"}],
            },
        },
        "authoring": {
            "source": {"$ref": "#/sources/authoring/main"},
            "destination": {"$ref": "#/destinations/ir/main"},
        },
        "packs": {
            "server": {
                "source": {"$ref": "#/sources/packs/local", "path": "nestjs"},
                "destination": {"$ref": "#/destinations/backend"},
                "inputs": {"package_name": "example"},
                "outputs": {"controller": {"path": ["src", "modules"]}},
            }
        },
    }


def test_example_uses_usage_shape_and_materializes_to_usage() -> None:
    example = DryvExample.model_validate(_example())
    usage = example.materialize_usage()

    assert example.resolved_actions("backend") == (("files", "format"),)
    assert usage.packs["server"].outputs["controller"].path == ["src", "modules"]
    command = usage.actions.files["format"].commands[0]
    assert not isinstance(command, str)
    assert command.run[0] == "bun"


def test_example_public_schema_remains_usage_shaped() -> None:
    properties = DryvExample.model_json_schema()["properties"]

    assert "raw_document" not in properties
    assert "$options" not in properties


def test_example_rejects_false_refs() -> None:
    value = _example()
    value["packs"]["server"]["destination"] = {"$ref": "#/destinations/missing"}
    with pytest.raises(ValidationError, match="undeclared code destination"):
        DryvExample.model_validate(value)


def test_hard_coded_field_is_default_and_options_are_ordered_alternatives() -> None:
    value = _example()
    value["actions"]["format"]["$options"] = {
        "commands": [
            [{"run": ["pnpm", "dlx", "prettier", "--write", "$(files)"]}],
            [{"run": ["npm", "exec", "--", "prettier", "--write", "$(files)"]}],
        ]
    }

    example = DryvExample.model_validate(value)
    choices = example.available_options()["#/actions/format/commands"]
    command_choices = cast(list[list[dict[str, list[str]]]], list(choices))

    assert len(choices) == 3
    assert command_choices[0][0]["run"][0] == "bun"
    assert command_choices[1][0]["run"][0] == "pnpm"
    assert command_choices[2][0]["run"][0] == "npm"
    command = example.materialize_usage().actions.files["format"].commands[0]
    assert not isinstance(command, str)
    assert command.run[0] == "bun"


def test_explicit_option_selection_materializes_the_selected_real_value() -> None:
    value = _example()
    value["actions"]["format"]["$options"] = {
        "commands": [
            [{"run": ["pnpm", "dlx", "prettier", "--write", "$(files)"]}],
            [{"run": ["npm", "exec", "--", "prettier", "--write", "$(files)"]}],
        ]
    }

    usage = DryvExample.model_validate(value).materialize_usage({"#/actions/format/commands": 1})

    command = usage.actions.files["format"].commands[0]
    assert not isinstance(command, str)
    assert command.run[0] == "pnpm"


def test_first_option_is_default_when_normal_field_is_absent() -> None:
    value = _example()
    value["packs"]["server"]["inputs"] = {
        "$options": {
            "package_name": [
                "first-package",
                "second-package",
            ]
        }
    }

    example = DryvExample.model_validate(value)

    assert example.materialize_usage().packs["server"].inputs["package_name"] == "first-package"
    selected = example.materialize_usage({"#/packs/server/inputs/package_name": 1})
    assert selected.packs["server"].inputs["package_name"] == "second-package"


def test_object_field_options_materialize_as_the_exact_usage_field_type() -> None:
    value = _example()
    value["packs"]["server"]["destination"] = {"$ref": "#/destinations/backend"}
    value["packs"]["server"]["$options"] = {
        "destination": [
            {"$ref": "#/destinations/backend", "root": ["src", "modules"]},
            {"$ref": "#/destinations/backend", "root": ["src", "generated"]},
        ]
    }

    example = DryvExample.model_validate(value)
    usage = example.materialize_usage({"#/packs/server/destination": 1})

    assert usage.packs["server"].destination.root == ["src", "modules"]


def test_array_field_options_are_a_list_of_complete_array_values() -> None:
    value = _example()
    value["destinations"]["backend"]["$options"] = {
        "actions": [
            [],
            [{"$ref": "#/actions/format"}],
        ]
    }

    example = DryvExample.model_validate(value)

    # Existing actions is the hard-coded default, then the listed alternatives.
    assert len(example.available_options()["#/destinations/backend/actions"]) == 3
    assert (
        example.materialize_usage({"#/destinations/backend/actions": 1})
        .destinations.code["backend"]
        .actions
        == []
    )


def test_invalid_option_value_is_rejected_against_normal_usage_contract() -> None:
    value = _example()
    value["actions"]["format"]["$options"] = {
        # commands is a list field, so each option must itself be a list.
        "commands": [{"run": ["pnpm", "exec", "prettier"]}]
    }

    with pytest.raises(ValidationError, match="invalid example option"):
        DryvExample.model_validate(value)


def test_options_must_be_non_empty_lists_without_named_ids() -> None:
    value = _example()
    value["packs"]["server"]["inputs"]["$options"] = {
        "package_name": {"bun": "first", "npm": "second"}
    }

    with pytest.raises(ValidationError, match="non-empty list"):
        DryvExample.model_validate(value)


def test_unknown_or_out_of_range_selection_is_rejected() -> None:
    value = _example()
    value["packs"]["server"]["inputs"]["$options"] = {"package_name": ["other"]}
    example = DryvExample.model_validate(value)

    with pytest.raises(ExampleMaterializationError) as unknown:
        example.materialize_usage({"#/packs/server/inputs/missing": 1})
    assert unknown.value.code == "example.options.selection_unknown"

    with pytest.raises(ExampleMaterializationError) as out_of_range:
        example.materialize_usage({"#/packs/server/inputs/package_name": 9})
    assert out_of_range.value.code == "example.options.selection_invalid"


def test_materialized_usage_contains_no_example_metadata() -> None:
    value = _example()
    value["packs"]["server"]["inputs"]["$options"] = {"package_name": ["other"]}

    usage = DryvExample.model_validate(value).materialize_usage(
        {"#/packs/server/inputs/package_name": 1}
    )

    assert "$options" not in repr(usage.model_dump(by_alias=True))


def test_example_does_not_add_special_runner_fields_to_usage_shape() -> None:
    value = _example()
    value["destinations"]["backend"]["runner"] = "bun"

    with pytest.raises(ValidationError, match="runner"):
        DryvExample.model_validate(value)
