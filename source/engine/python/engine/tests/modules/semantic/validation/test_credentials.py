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
                    "token": {
                        "kind": "property",
                        "$ref": "#/properties/primitives/auth.Token",
                        **({"optional": True} if optional else {}),
                    }
                },
            }
        },
        "operations": {
            "auth.SignIn": {
                "group": _G,
                "feature": {"$ref": "#/features/auth.Session"},
                "role": "action",
                "output": {"value": {"$ref": "#/schemas/auth.Result"}},
                "facets": {
                    "http": {
                        "method": "POST",
                        "path": "/sign-in",
                        "outputs": [{"port": {"$ref": _OP, "direction": "output"}, "response": {}}],
                        "issue": {
                            "cookie": {"kind": "cookie", "name": "session"},
                            "field": "token",
                        },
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


def test_a_file_cannot_travel_in_the_address() -> None:
    raw = {
        "version": "dryv.ir/v1alpha1",
        "key": "files",
        "info": {"title": "Files", "version": "1"},
        "groups": {"auth": {}},
        "features": {"auth.Session": {"group": _G}},
        "properties": {
            "primitives": {
                "auth.Scan": {"group": _G, "type": "file", "media_types": ["application/pdf"]}
            }
        },
        "operations": {
            "auth.SignIn": {
                "group": _G,
                "feature": {"$ref": "#/features/auth.Session"},
                "role": "action",
                "input": {
                    "fields": [
                        {"name": "scan", "value": {"$ref": "#/properties/primitives/auth.Scan"}}
                    ]
                },
                "facets": {
                    "http": {
                        "method": "POST",
                        "path": "/scan",
                        "inputs": [
                            {
                                "port": {"$ref": _OP, "direction": "input", "field": "scan"},
                                "source": {"kind": "query", "name": "scan"},
                            }
                        ],
                    }
                },
            }
        },
    }
    result = validate_runtime_ir(DryvIR.model_validate(raw))
    assert "ir.http.file_transport_invalid" in [item.code for item in result.diagnostics]
