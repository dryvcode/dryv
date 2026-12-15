from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    effective_storage_indexes,
)


def _ir(fields: list[str]) -> DryvIR:
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "unique-test",
            "info": {"title": "Unique test", "version": "1"},
            "groups": {"teams": {}},
            "properties": {
                "primitives": {
                    "teams.Email": {
                        "group": {"$ref": "#/groups/teams"},
                        "type": "string",
                        "kind": "text",
                    }
                }
            },
            "failures": {
                "teams.AlreadyInvited": {
                    "group": {"$ref": "#/groups/teams"},
                    "code": "ALREADY_INVITED",
                }
            },
            "schemas": {
                "teams.Invitation": {
                    "group": {"$ref": "#/groups/teams"},
                    "fields": {
                        "email": {"kind": "property", "$ref": "#/properties/primitives/teams.Email"}
                    },
                    "facets": {"storage": {"name": "invitations", "primary_key": ["email"]}},
                    "unique": [
                        {"fields": fields, "failure": {"$ref": "#/failures/teams.AlreadyInvited"}}
                    ],
                }
            },
        }
    )


def test_a_unique_rule_is_enforced_as_a_named_index() -> None:
    ir = _ir(["email"])

    assert not validate_runtime_ir(ir).diagnostics
    (index,) = effective_storage_indexes(ir, "teams.Invitation")
    assert index.unique and index.name == "teams_invitation_email_unique"


def test_a_unique_rule_names_fields_of_its_schema() -> None:
    codes = {item.code for item in validate_runtime_ir(_ir(["missing"])).diagnostics}

    assert "ir.schema.unique_invalid" in codes
