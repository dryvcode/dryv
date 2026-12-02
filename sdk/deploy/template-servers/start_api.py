"""Create URL-only Template Server descriptors and start the API process."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal, TypedDict

import yaml


class TemplateServerEntry(TypedDict):
    kind: Literal["TEMPLATE_SERVER"]
    name: str
    url: str


class TemplateServerDescriptor(TypedDict):
    apiVersion: Literal["dryv.server/v1alpha1"]
    servers: list[TemplateServerEntry]


SERVERS = (
    ("jinja", "DRYV_TEMPLATE_SERVER_JINJA_URL", "http://jinja:8765"),
    (
        "handlebars",
        "DRYV_TEMPLATE_SERVER_HANDLEBARS_URL",
        "http://handlebars:8766",
    ),
    ("mustache", "DRYV_TEMPLATE_SERVER_MUSTACHE_URL", "http://mustache:8767"),
    ("liquid", "DRYV_TEMPLATE_SERVER_LIQUID_URL", "http://liquid:8768"),
)


def main() -> None:
    directory = Path("/tmp/dryv-template-servers")
    directory.mkdir(parents=True, exist_ok=True)
    arguments = ["dryv-api", "serve", "--host", "0.0.0.0", "--port", "8750", "--no-color"]

    for name, environment_name, default_url in SERVERS:
        url = os.environ.get(environment_name, default_url).strip()
        if not url:
            raise ValueError(f"{environment_name} must contain a Template Server URL")
        descriptor = directory / f"{name}.yaml"
        document: TemplateServerDescriptor = {
            "apiVersion": "dryv.server/v1alpha1",
            "servers": [{"kind": "TEMPLATE_SERVER", "name": name, "url": url}],
        }
        descriptor.write_text(
            yaml.safe_dump(document, sort_keys=False),
            encoding="utf-8",
        )
        arguments.extend(("--template-server", str(descriptor)))

    max_request_size = os.environ.get("DRYV_API_MAX_REQUEST_SIZE_MB", "64").strip()
    arguments.extend(("--max-request-size-mb", max_request_size))
    os.execvp(arguments[0], arguments)


if __name__ == "__main__":
    main()
