"""Every issued credential has an independent value that is omitted from the body."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.interfaces.facets import HttpCredential, HttpResponseHeader
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_G = {"$ref": "#/groups/auth"}
_OP = "#/operations/auth.SignIn"


def _route(*, optional: bool = True) -> DryvIR:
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
                    "device": {
                        "kind": "property",
                        "$ref": "#/properties/primitives/auth.Token",
                        "optional": True,
                    },
                    "token": {
                        "kind": "property",
                        "$ref": "#/properties/primitives/auth.Token",
                        **({"optional": True} if optional else {}),
                    },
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
                        "issue": [
                            {"cookie": {"kind": "cookie", "name": "device"}, "field": "device"},
                            {"cookie": {"kind": "cookie", "name": "session"}, "field": "token"},
                        ],
                    }
                },
            }
        },
    }
    return DryvIR.model_validate(raw)


def _codes(ir: DryvIR) -> list[str]:
    return [item.code for item in validate_runtime_ir(ir).diagnostics if item.severity == "error"]


def test_each_issued_value_must_be_optional() -> None:
    assert _codes(_route()) == []
    assert _codes(_route(optional=False)) == ["ir.http.credential_issue_invalid"]


def test_response_cannot_set_a_cookie_twice_or_issue_the_same_field_twice() -> None:
    for conflict in ("cookie", "field", "clear", "double-clear"):
        ir = _route()
        route = ir.operations["auth.SignIn"].facets.http
        assert route is not None
        first, second = route.issue
        if conflict == "cookie":
            route.issue[1] = second.model_copy(update={"cookie": first.cookie})
        elif conflict == "field":
            route.issue[1] = second.model_copy(update={"field": first.field})
        elif conflict == "clear":
            route.clear.append(second.cookie)
        else:
            route.issue.clear()
            route.clear.extend([first.cookie, first.cookie])
        assert _codes(ir) == ["ir.http.credential_duplicate"], conflict


def test_later_binding_cannot_use_a_bearer_or_an_unknown_field() -> None:
    ir = _route()
    route = ir.operations["auth.SignIn"].facets.http
    assert route is not None
    second = route.issue[1]
    bearer = HttpCredential(kind="bearer")
    route.issue[1] = second.model_copy(update={"cookie": bearer, "field": "missing"})
    assert _codes(ir) == ["ir.http.credential_not_cookie", "ir.http.credential_issue_invalid"]


def test_later_issued_field_cannot_also_supply_a_header() -> None:
    ir = _route()
    route = ir.operations["auth.SignIn"].facets.http
    assert route is not None
    route.outputs[0].response.headers.append(HttpResponseHeader(name="X-Secret", field="token"))
    assert "ir.http.credential_issue_invalid" in _codes(ir)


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
