from __future__ import annotations

import json

import pytest
from dryv.api.plugins.templates import parse_json_object
from jinja2 import UndefinedError

from dryv.templating.jinja.rendering import JinjaRenderer


def test_renderer_uses_explicit_nested_json_context() -> None:
    renderer = JinjaRenderer()
    context = parse_json_object(
        {
            "schema": {
                "name": "User",
                "fields": ["id", "email"],
            }
        }
    )
    configuration = parse_json_object({"keepTrailingNewline": True})

    content = "".join(
        renderer.generate(
            template="{{ schema.name }}: {{ schema.fields | join(', ') }}\n",
            context=context,
            configuration=configuration,
        )
    )

    assert content == "User: id, email\n"


def test_renderer_supports_strict_undefined_configuration() -> None:
    renderer = JinjaRenderer()

    with pytest.raises(UndefinedError):
        "".join(
            renderer.generate(
                template="{{ missing }}",
                context=parse_json_object({}),
                configuration=parse_json_object({"undefined": "strict"}),
            )
        )


def test_renderer_exposes_nested_symbol_use_through_attribute_access() -> None:
    renderer = JinjaRenderer()
    context = parse_json_object(
        {
            "field": {
                "symbols": {
                    "entity": {
                        "name": "UserEntity",
                        "use": "UsersDomainUserEntity",
                        "alias": "UsersDomainUserEntity",
                    }
                }
            }
        }
    )

    content = "".join(
        renderer.generate(
            template="{{ field.symbols.entity.use }}",
            context=context,
            configuration=parse_json_object({"undefined": "strict"}),
        )
    )

    assert content == "UsersDomainUserEntity"


def test_tojson_serializes_nested_typed_context_views() -> None:
    payload = {
        "examples": [
            {"name": "Jirani <shop>", "tags": ["mboga", '"fresh"'], "open": True, "optional": None}
        ]
    }
    content = "".join(
        JinjaRenderer().generate(
            template="{{ data | tojson }}",
            context=parse_json_object({"data": payload}),
            configuration=parse_json_object({}),
        )
    )
    assert json.loads(content) == payload
    assert "<shop>" not in content


def test_tojson_handles_array_at_root() -> None:
    content = "".join(
        JinjaRenderer().generate(
            template="{{ examples | tojson }}",
            context=parse_json_object({"examples": [1, None, {"nested": [False, "sw"]}]}),
            configuration=parse_json_object({}),
        )
    )
    assert json.loads(content) == [1, None, {"nested": [False, "sw"]}]
