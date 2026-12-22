"""A route can take a path parameter and body fields together: each input field binds to its own source."""

from __future__ import annotations

from typing import Any

import pytest

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_G = {"$ref": "#/groups/notes"}
_OP = "#/operations/notes.Rename"


def _prop(name: str) -> str:
    return f"#/properties/primitives/notes.{name}"


def _raw(bindings: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "path-and-body",
        "info": {"title": "Path and body", "version": "1"},
        "groups": {"notes": {}},
        "features": {"notes.Edit": {"group": _G}},
        "properties": {
            "primitives": {
                "notes.Id": {"group": _G, "type": "string", "kind": "text"},
                "notes.Title": {"group": _G, "type": "string", "kind": "text"},
                "notes.Body": {"group": _G, "type": "string", "kind": "text"},
            }
        },
        "operations": {
            "notes.Rename": {
                "group": _G,
                "feature": {"$ref": "#/features/notes.Edit"},
                "role": "action",
                "input": {
                    "fields": [
                        {"name": "id", "value": {"$ref": _prop("Id")}},
                        {"name": "title", "value": {"$ref": _prop("Title")}},
                        {"name": "text", "value": {"$ref": _prop("Body")}},
                    ]
                },
                "facets": {"http": {"method": "PATCH", "path": "/notes/{id}", "inputs": bindings}},
            }
        },
    }


def _port(field: str) -> dict[str, Any]:
    return {"$ref": _OP, "direction": "input", "field": field}


def _codes(raw: dict[str, Any]) -> list[str]:
    result = validate_runtime_ir(DryvIR.model_validate(raw))
    return [item.code for item in result.diagnostics if item.severity == "error"]


def test_a_path_parameter_and_body_fields_are_bound_field_by_field() -> None:
    body = {"kind": "body", "representation": {"kind": "json"}}
    bindings = [
        {"port": _port("id"), "source": {"kind": "path", "name": "id"}},
        {"port": _port("title"), "source": body},
        {"port": _port("text"), "source": body},
    ]
    assert _codes(_raw(bindings)) == []


def test_an_unbound_field_or_an_unbound_placeholder_is_still_reported() -> None:
    body = {"kind": "body", "representation": {"kind": "json"}}
    only_body = [{"port": _port("title"), "source": body}]
    codes = _codes(_raw(only_body))
    assert "ir.http.path_placeholder_unbound" in codes
    assert "ir.http.required_input_unbound" in codes


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_a_request_without_a_body_cannot_bind_one(method: str) -> None:
    raw = _raw([{"port": _port("id"), "source": {"kind": "path", "name": "id"}}])
    http = raw["operations"]["notes.Rename"]["facets"]["http"]
    http["method"] = method
    http["inputs"] += [
        {"port": _port("title"), "source": {"kind": "body"}},
        {"port": _port("text"), "source": {"kind": "query", "name": "text"}},
    ]
    assert _codes(raw) == ["ir.http.body_not_allowed"]


def _group_root(raw: dict[str, Any], root: str, path: str) -> dict[str, Any]:
    raw["groups"]["notes"] = {"facets": {"http": {"root": root}}}
    raw["operations"]["notes.Rename"]["facets"]["http"]["path"] = path
    return raw


def test_a_group_root_placeholder_is_placed_by_a_binding_on_every_route_beneath_it() -> None:
    body = {"kind": "body", "representation": {"kind": "json"}}
    bindings = [
        {"port": _port("id"), "source": {"kind": "path", "name": "id"}},
        {"port": _port("title"), "source": body},
        {"port": _port("text"), "source": body},
    ]
    raw = _group_root(_raw(bindings), "/v1/{id}", "/rename")
    assert _codes(raw) == []


def test_a_group_root_placeholder_nobody_binds_is_still_reported() -> None:
    body = {"kind": "body", "representation": {"kind": "json"}}
    bindings = [
        {"port": _port("id"), "source": body},
        {"port": _port("title"), "source": body},
        {"port": _port("text"), "source": body},
    ]
    raw = _group_root(_raw(bindings), "/v1/{id}", "/rename")
    assert "ir.http.path_placeholder_unbound" in _codes(raw)


@pytest.mark.parametrize(
    ("app_root", "group_root", "path"),
    [
        ("/api", "/notes", "/{id}/{id}"),
        ("/api", "/notes/{id}", "/{id}"),
        ("/{id}", "/notes", "/{id}"),
    ],
)
def test_placeholder_names_are_unique_on_the_joined_route(
    app_root: str, group_root: str, path: str
) -> None:
    body = {"kind": "body", "representation": {"kind": "json"}}
    raw = _group_root(
        _raw(
            [
                {"port": _port("id"), "source": {"kind": "path", "name": "id"}},
                {"port": _port("title"), "source": body},
                {"port": _port("text"), "source": body},
            ]
        ),
        group_root,
        path,
    )
    raw["applications"] = {
        "api": {"groups": [_G], "provides": [{"$ref": _OP}], "facets": {"http": {"root": app_root}}}
    }
    assert _codes(raw) == ["ir.http.path_placeholder_repeated"]
    raw["operations"]["notes.Rename"]["facets"]["http"]["path"] = "/rename"
    if app_root == "/api" and group_root == "/notes":
        raw["applications"]["api"]["facets"]["http"]["root"] = "/api/{id}"
    assert _codes(raw) == []
