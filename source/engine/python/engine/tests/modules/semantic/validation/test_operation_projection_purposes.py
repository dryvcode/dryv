from __future__ import annotations

from typing import Literal

import pytest

from dryv.engine.contracts.semantic import DryvIR, OperationRole, ProjectionPurpose
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _ir(
    *,
    role: OperationRole,
    direction: Literal["input", "output"],
    purpose: ProjectionPurpose,
    projected: bool = True,
) -> DryvIR:
    operation: dict[str, object] = {
        "group": {"$ref": "#/groups/test"},
        "role": role,
    }
    schema_ref = "#/schemas/test.Shape" if projected else "#/schemas/test.Source"
    if direction == "input":
        operation["input"] = {"schema": {"$ref": schema_ref}}
    else:
        operation["output"] = {"value": {"$ref": schema_ref}}
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "operation-projection-purpose",
            "info": {"title": "Operation projection purpose", "version": "1"},
            "groups": {"test": {}},
            "properties": {
                "primitives": {
                    "test.Text": {
                        "group": {"$ref": "#/groups/test"},
                        "type": "string",
                        "kind": "text",
                    }
                }
            },
            "schemas": {
                "test.Source": {
                    "group": {"$ref": "#/groups/test"},
                    "fields": {
                        "name": {
                            "kind": "property",
                            "$ref": "#/properties/primitives/test.Text",
                            "query": {"filter": ["equal"]},
                        }
                    },
                },
                "test.Shape": {
                    "group": {"$ref": "#/groups/test"},
                    "projection": {
                        "source": {"$ref": "#/schemas/test.Source"},
                        "purpose": purpose,
                        "fields": {"name": {"from": "name"}},
                    },
                },
            },
            "operations": {"test.Operation": operation},
        }
    )


@pytest.mark.parametrize(
    ("role", "direction", "purpose"),
    [
        ("create", "input", "create"),
        ("update", "input", "edit"),
        ("delete", "input", "query"),
        ("detail", "input", "query"),
        ("list", "input", "query"),
        ("search", "input", "query"),
        ("create", "output", "read"),
        ("update", "output", "read"),
        ("delete", "output", "read"),
        ("detail", "output", "read"),
        ("list", "output", "read"),
        ("search", "output", "read"),
        ("create", "input", "custom"),
        ("update", "output", "custom"),
        ("validate", "input", "read"),
        ("transform", "output", "create"),
        ("action", "input", "edit"),
    ],
)
def test_operation_roles_accept_compatible_projection_purposes(
    role: OperationRole,
    direction: Literal["input", "output"],
    purpose: ProjectionPurpose,
) -> None:
    result = validate_runtime_ir(_ir(role=role, direction=direction, purpose=purpose))

    assert not any(
        item.code == "ir.operation.projection_purpose_incompatible" for item in result.diagnostics
    )


@pytest.mark.parametrize(
    ("role", "direction", "purpose"),
    [
        ("create", "input", "read"),
        ("update", "input", "create"),
        ("delete", "input", "edit"),
        ("detail", "input", "create"),
        ("list", "input", "read"),
        ("search", "input", "edit"),
        ("create", "output", "create"),
        ("update", "output", "edit"),
        ("delete", "output", "query"),
        ("detail", "output", "create"),
        ("list", "output", "edit"),
        ("search", "output", "query"),
    ],
)
def test_operation_roles_reject_incompatible_projection_purposes(
    role: OperationRole,
    direction: Literal["input", "output"],
    purpose: ProjectionPurpose,
) -> None:
    result = validate_runtime_ir(_ir(role=role, direction=direction, purpose=purpose))
    diagnostics = [
        item
        for item in result.diagnostics
        if item.code == "ir.operation.projection_purpose_incompatible"
    ]

    assert len(diagnostics) == 1
    assert diagnostics[0].path.endswith(
        "/input/schema" if direction == "input" else "/output/value"
    )
    assert f"operation role {role}" in diagnostics[0].message
    assert f"has purpose {purpose}" in diagnostics[0].message


def test_non_projected_schemas_remain_valid_for_crud_roles() -> None:
    result = validate_runtime_ir(
        _ir(role="create", direction="input", purpose="create", projected=False)
    )

    assert not any(
        item.code == "ir.operation.projection_purpose_incompatible" for item in result.diagnostics
    )
