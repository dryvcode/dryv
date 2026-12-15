from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.schemas import soft_delete_marker
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _ir(marker: str) -> DryvIR:
    group = {"$ref": "#/groups/teams"}
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "soft-delete-test",
            "info": {"title": "Soft delete test", "version": "1"},
            "groups": {"teams": {}},
            "properties": {
                "temporal": {
                    "teams.Removed": {"group": group, "kind": "instant", "precision": "microsecond"}
                }
            },
            "schemas": {
                "teams.Archived": {
                    "group": group,
                    "abstract": True,
                    "soft_delete": marker,
                    "fields": {
                        "deletedAt": {
                            "kind": "property",
                            "$ref": "#/properties/temporal/teams.Removed",
                            "nullable": True,
                        }
                    },
                },
                "teams.Membership": {
                    "group": group,
                    "extends": {"$ref": "#/schemas/teams.Archived"},
                },
            },
        }
    )


def test_the_marker_is_inherited() -> None:
    ir = _ir("deletedAt")

    assert not validate_runtime_ir(ir).diagnostics
    assert soft_delete_marker(ir, "teams.Membership") == "deletedAt"


def test_the_marker_is_a_nullable_instant_of_the_schema() -> None:
    codes = {item.code for item in validate_runtime_ir(_ir("missing")).diagnostics}

    assert "ir.schema.soft_delete_invalid" in codes
