from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.composition.theme import CubicBezierThemeToken
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _document() -> dict[str, Any]:
    return {
        "version": "dryv.ir/v1alpha1",
        "key": "portable-experience",
        "info": {"title": "Portable experience", "version": "1"},
        "groups": {"users": {}},
        "properties": {
            "primitives": {
                "users.Name": {
                    "group": {"$ref": "#/groups/users"},
                    "type": "string",
                    "kind": "text",
                }
            }
        },
        "schemas": {
            "users.User": {
                "group": {"$ref": "#/groups/users"},
                "fields": {
                    "name": {
                        "kind": "property",
                        "$ref": "#/properties/primitives/users.Name",
                    }
                },
            }
        },
        "operations": {
            "users.Create": {
                "group": {"$ref": "#/groups/users"},
                "input": {"schema": {"$ref": "#/schemas/users.User"}},
                "output": {"value": {"$ref": "#/schemas/users.User"}},
            },
            "users.OpenCreate": {"group": {"$ref": "#/groups/users"}},
        },
        "surfaces": {
            "users.Web": {
                "kind": "web",
                "group": {"$ref": "#/groups/users"},
            }
        },
        "views": {
            "users.List": {
                "group": {"$ref": "#/groups/users"},
                "parts": {
                    "users": {
                        "kind": "present",
                        "collection": "table",
                        "source": {
                            "port": {
                                "$ref": "#/operations/users.Create",
                                "direction": "output",
                            }
                        },
                    },
                    "create": {
                        "kind": "invoke",
                        "emphasis": "primary",
                        "operation": {"$ref": "#/operations/users.OpenCreate"},
                    },
                },
                "presentations": {
                    "web": {
                        "surface": {"$ref": "#/surfaces/users.Web"},
                        "layout": "master-detail",
                        "peers": [{"$ref": "#/views/users.Create"}],
                    }
                },
            },
            "users.Create": {
                "group": {"$ref": "#/groups/users"},
                "parts": {
                    "form": {
                        "kind": "collect",
                        "flow": "overlay",
                        "target": {
                            "port": {
                                "$ref": "#/operations/users.Create",
                                "direction": "input",
                            }
                        },
                    }
                },
                "presentations": {"web": {"surface": {"$ref": "#/surfaces/users.Web"}}},
            },
        },
        "themes": {
            "users.Brand": {
                "group": {"$ref": "#/groups/users"},
                "tokens": {
                    "foundation.ink": {"kind": "color", "value": "#10201a"},
                    "foundation.paper": {"kind": "color", "value": "#f7fbf9"},
                    "alias.ink": {
                        "kind": "color",
                        "value": {"token": "foundation.ink"},
                    },
                },
                "roles": {
                    "content.primary": {"token": "alias.ink"},
                    "surface.background": {"token": "foundation.paper"},
                },
                "modes": {
                    "dark": {
                        "color_scheme": "dark",
                        "roles": {"surface.background": {"token": "foundation.ink"}},
                    }
                },
            }
        },
        "applications": {
            "users.Admin": {
                "groups": [{"$ref": "#/groups/users"}],
                "surfaces": [{"$ref": "#/surfaces/users.Web"}],
                "theme": {"$ref": "#/themes/users.Brand"},
                "destinations": {
                    "users": {"view": {"$ref": "#/views/users.List"}},
                    "create": {
                        "view": {"$ref": "#/views/users.Create"},
                        "presentation": "web",
                    },
                },
                "transitions": {
                    "create-user": {
                        "from": "users",
                        "to": "create",
                        "operation": {"$ref": "#/operations/users.OpenCreate"},
                        "kind": "overlay",
                    }
                },
            }
        },
    }


def test_portable_experience_contract_validates() -> None:
    ir = DryvIR.model_validate(_document())
    result = validate_runtime_ir(ir)

    assert result.valid, result.diagnostics
    assert ir.views["users.List"].parts["users"].collection == "table"  # type: ignore[union-attr]
    assert ir.views["users.Create"].parts["form"].flow == "overlay"  # type: ignore[union-attr]
    assert ir.applications["users.Admin"].theme is not None


def test_theme_aliases_must_resolve_without_cycles_and_preserve_type() -> None:
    missing = _document()
    missing["themes"]["users.Brand"]["tokens"]["alias.ink"]["value"] = {"token": "missing"}
    missing_codes = {
        item.code for item in validate_runtime_ir(DryvIR.model_validate(missing)).diagnostics
    }
    assert "ir.theme.token_invalid" in missing_codes

    cyclic = _document()
    tokens = cyclic["themes"]["users.Brand"]["tokens"]
    tokens["foundation.ink"]["value"] = {"token": "alias.ink"}
    cyclic_codes = {
        item.code for item in validate_runtime_ir(DryvIR.model_validate(cyclic)).diagnostics
    }
    assert "ir.theme.token_invalid" in cyclic_codes

    wrong_type = _document()
    tokens = wrong_type["themes"]["users.Brand"]["tokens"]
    tokens["spacing"] = {
        "kind": "dimension",
        "value": {"value": 8, "unit": "px"},
    }
    wrong_type["themes"]["users.Brand"]["roles"]["content.primary"] = {"token": "spacing"}
    diagnostics = validate_runtime_ir(DryvIR.model_validate(wrong_type)).diagnostics
    assert any(item.code == "ir.theme.role_type_invalid" for item in diagnostics)


def test_navigation_requires_reachable_destinations_and_overlay_flow() -> None:
    data = deepcopy(_document())
    application = data["applications"]["users.Admin"]
    application["surfaces"] = []
    application["transitions"]["create-user"]["to"] = "missing"

    codes = {item.code for item in validate_runtime_ir(DryvIR.model_validate(data)).diagnostics}

    assert "ir.navigation.surface_unreachable" in codes
    assert "ir.navigation.destination_unresolved" in codes


def test_curve_from_parsed_json_requires_exactly_four_coordinates() -> None:
    curve = CubicBezierThemeToken.model_validate({"value": [0.2, 0, 0.4, 1]})
    assert curve.model_dump(mode="json")["value"] == [0.2, 0, 0.4, 1]
    for invalid in ([0, 1], [0, 1, 2, 3, 4], [0, "1", 2, 3]):
        with pytest.raises(ValidationError):
            CubicBezierThemeToken.model_validate({"value": invalid})
