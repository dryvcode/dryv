from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def document() -> DryvIR:
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "shop",
            "info": {"title": "Shop", "version": "1"},
            "groups": {"domain": {}},
            "operations": {"domain.CreateOrder": {"group": {"$ref": "#/groups/domain"}}},
            "applications": {
                "database": {"provides": [{"$ref": "#/operations/domain.CreateOrder"}]},
                "api": {
                    "provides": [{"$ref": "#/operations/domain.CreateOrder"}],
                    "consumes": [
                        {
                            "application": {"$ref": "#/applications/database"},
                            "operation": {"$ref": "#/operations/domain.CreateOrder"},
                        }
                    ],
                },
                "web": {
                    "consumes": [
                        {
                            "application": {"$ref": "#/applications/api"},
                            "operation": {"$ref": "#/operations/domain.CreateOrder"},
                        }
                    ]
                },
            },
        }
    )


def test_client_api_database_sides_share_contract_without_implicit_provision() -> None:
    ir = document()
    assert validate_runtime_ir(ir).valid
    assert not ir.applications["web"].provides


def test_missing_provider_and_unprovided_operation_are_actionable() -> None:
    ir = document()
    del ir.applications["database"]
    assert "ir.application.provider_missing" in {
        d.code for d in validate_runtime_ir(ir).diagnostics
    }
    ir = document()
    ir.applications["database"].provides.clear()
    assert "ir.application.operation_not_provided" in {
        d.code for d in validate_runtime_ir(ir).diagnostics
    }


def test_reciprocal_runtime_connections_do_not_create_a_validation_cycle() -> None:
    ir = document()
    ir.applications["database"].consumes.extend(ir.applications["web"].consumes)
    assert validate_runtime_ir(ir).valid
