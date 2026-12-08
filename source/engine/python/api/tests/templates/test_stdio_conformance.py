"""Every stdio Template Server gives the shared rich-context requirements, as the HTTP servers do."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import pytest
from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateResource,
    TemplateSnapshot,
)

from dryv.api.plugins.templates import load_server_descriptors
from dryv.api.plugins.templates.stdio_client import StdioTemplateServerClient

_API = Path(__file__).resolve().parents[2]
_CONFORMANCE = _API.parents[2] / "plugins" / "templating" / "_conformance"
_FILES = {
    "jinja": "rich-context.j2",
    "handlebars": "rich-context.hbs",
    "liquid": "rich-context.liquid",
}


@pytest.mark.parametrize("name", sorted(_FILES))
def test_stdio_server_analysis_matches_the_shared_expectation(name: str) -> None:
    registry = _API / "dryv.server.yaml"
    descriptor = next(d for d in load_server_descriptors(registry) if d.name == name)
    assert descriptor.stdio_command is not None
    if shutil.which(descriptor.stdio_command[0]) is None:
        pytest.skip(f"{descriptor.stdio_command[0]} is not installed")

    async def run() -> list[str]:
        client = await StdioTemplateServerClient.connect(descriptor, cwd=registry.parent)
        try:
            source = _FILES[name]
            snapshot = TemplateSnapshot(
                provider=RendererProvider(
                    name=client.info.name,
                    version=client.info.version,
                    analysis=True,
                    strict=True,
                    hermetic=True,
                ),
                root=source,
                resources=(TemplateResource.create(source, (_CONFORMANCE / source).read_text()),),
            )
            result = await client.analyze(TemplateAnalysisRequest(snapshot=snapshot))
            return [item.path for item in result.requirements.exact]
        finally:
            await client.close()

    paths = asyncio.run(run())
    leaves = [
        path
        for path in paths
        if not any(o != path and o.startswith((path + ".", path + "[")) for o in paths)
    ]
    expected = json.loads((_CONFORMANCE / "rich-context.expected.json").read_text())
    assert sorted(leaves) == sorted(expected)
