"""A geometry field can appear in an invariant through the spatial `area` function."""

from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir

_G = {"$ref": "#/groups/land"}


def _ir(field: str = "shape") -> DryvIR:
    return DryvIR.model_validate(
        {
            "version": "dryv.ir/v1alpha1",
            "key": "geometry-invariants",
            "info": {"title": "Geometry invariants", "version": "1"},
            "groups": {"land": {}},
            "properties": {
                "primitives": {"land.Name": {"group": _G, "type": "string", "kind": "text"}}
            },
            "expressions": {
                "land.HasArea": {
                    "group": _G,
                    "value": {
                        "operator": "greater-than",
                        "left": {"function": "area", "field": field},
                        "right": {"value": 0},
                    },
                }
            },
            "schemas": {
                "land.Plot": {
                    "group": _G,
                    "fields": {
                        "name": {"kind": "property", "$ref": "#/properties/primitives/land.Name"},
                        "shape": {
                            "kind": "geometry",
                            "geometry": {"shape": "polygon", "srid": 4326},
                        },
                    },
                    "invariants": [
                        {"name": "hasArea", "rule": {"$ref": "#/expressions/land.HasArea"}}
                    ],
                }
            },
        }
    )


def test_an_invariant_can_read_the_area_of_a_geometry_field() -> None:
    assert [d for d in validate_runtime_ir(_ir()).diagnostics if d.severity == "error"] == []


def test_an_invariant_on_a_missing_geometry_field_is_still_an_error() -> None:
    assert [d for d in validate_runtime_ir(_ir("outline")).diagnostics if d.severity == "error"]
