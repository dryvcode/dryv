"""Pure Jinja rendering capability used by the template server."""

from __future__ import annotations

from collections.abc import Iterator

from dryv.api.contracts.json import JsonObject
from jinja2 import Environment, StrictUndefined

from .configuration import JinjaRenderConfiguration
from .context import JsonObjectView, json_default


class JinjaRenderer:
    def generate(
        self,
        *,
        template: str,
        context: JsonObject,
        configuration: JsonObject,
    ) -> Iterator[str]:
        options = JinjaRenderConfiguration.from_contract(configuration)
        environment = Environment(
            undefined=StrictUndefined,
            autoescape=options.autoescape,
            trim_blocks=options.trim_blocks,
            lstrip_blocks=options.lstrip_blocks,
            keep_trailing_newline=options.keep_trailing_newline,
        )
        environment.policies["json.dumps_kwargs"] = {"sort_keys": True, "default": json_default}
        compiled = environment.from_string(template)
        for chunk in compiled.generate(JsonObjectView(context)):
            yield str(chunk)
