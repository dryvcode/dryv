"""A route issues only a cookie, from a value that may be absent from the body."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_G = {"$ref": "#/groups/auth"}
_OP = "#/operations/auth.SignIn"


def _codes(*, optional: bool) -> list[str]:
    raw = {
        "version": "dryv.ir/v1alpha1",
        "key": "credentials",
        "info": {"title": "Credentials", "version": "1"},
        "groups": {"auth": {}},
        "features": {"auth.Session": {"group": _G}},
        "properties": {
            "primitives": {"auth.Token": {"group": _G, "type": "string", "kind": "text"}}
        },
        "schemas": {
            "auth.Result": {
                "group": _G,
                "fields": {
                    "token": {"$ref": "#/properties/primitives/auth.Token", "optional": optional}
                },
            }
        },
        "operations": {
            "auth.SignIn": {
                "group": _G,
                "feature": {"$ref": "#/features/auth.Session"},
                "role": "action",
                "output": {"$ref": "#/schemas/auth.Result"},
                "facets": {
                    "http": {
                        "method": "POST",
                        "path": "/sign-in",
                        "outputs": [{"port": {"$ref": _OP, "direction": "output"}, "response": {}}],
                        "issue": {"cookie": {"kind": "cookie", "name": "session"}, "field": "token"},
                    }
                },
            }
        },
    }
    result = validate_runtime_ir(DryvIR.model_validate(raw))
    return [item.code for item in result.diagnostics if item.severity == "error"]


def test_the_issued_value_must_be_optional() -> None:
    assert _codes(optional=True) == []
    assert _codes(optional=False) == ["ir.http.credential_issue_invalid"]
