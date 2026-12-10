from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from aiohttp.test_utils import TestServer
from dryv.api.plugins.templates import (
    TemplateProtocolError,
    TemplateServerClient,
    parse_json_object,
)
from dryv.engine.contracts.generation.templates import (
    RendererContext,
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateRenderRequest,
    TemplateResource,
    TemplateSnapshot,
)

from dryv.templating.jinja import __version__
from dryv.templating.jinja.server import create_app


def _descriptor(tmp_path: Path, server: TestServer) -> Path:
    descriptor = tmp_path / "dryv.server.yaml"
    descriptor.write_text(
        "apiVersion: dryv.server/v1alpha1\n"
        "servers:\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: jinja\n"
        f"    url: {str(server.make_url('/')).rstrip('/')}\n",
        encoding="utf-8",
    )
    return descriptor


def test_template_server_renders_over_dryv_protocol(tmp_path: Path) -> None:
    async def exercise() -> None:
        server = TestServer(create_app())
        await server.start_server()
        try:
            async with await TemplateServerClient.connect(_descriptor(tmp_path, server)) as client:
                assert client.info.name == "jinja"
                assert client.info.protocol_version == "dryv.templates/v1alpha1"
                assert "analysis.v1alpha1" in client.info.capabilities
                assert "analysis.v1alpha2" not in client.info.capabilities
                async with await client.open_session("jinja-test") as session:
                    await session.put_template("greeting", "Hello {{ name }}!\n")
                    content = await session.render_file(
                        file_id="file-1",
                        template_id="greeting",
                        context=parse_json_object({"name": "User"}),
                        configuration=parse_json_object({"keepTrailingNewline": True}),
                    )
                    assert content == "Hello User!\n"
        finally:
            await server.close()

    asyncio.run(exercise())


def test_template_server_reports_unknown_template_as_protocol_failure(tmp_path: Path) -> None:
    async def exercise() -> None:
        server = TestServer(create_app())
        await server.start_server()
        try:
            async with (
                await TemplateServerClient.connect(_descriptor(tmp_path, server)) as client,
                await client.open_session("jinja-missing-template") as session,
            ):
                with pytest.raises(TemplateProtocolError, match="unknown templateId"):
                    await session.render_file(
                        file_id="missing-template",
                        template_id="missing",
                        context=parse_json_object({}),
                    )
        finally:
            await server.close()

    asyncio.run(exercise())


def test_template_server_reports_invalid_renderer_configuration(tmp_path: Path) -> None:
    async def exercise() -> None:
        server = TestServer(create_app())
        await server.start_server()
        try:
            async with (
                await TemplateServerClient.connect(_descriptor(tmp_path, server)) as client,
                await client.open_session("jinja-invalid-config") as session,
            ):
                await session.put_template("greeting", "Hello")
                with pytest.raises(
                    TemplateProtocolError,
                    match="unsupported Jinja configuration field",
                ):
                    await session.render_file(
                        file_id="invalid-config",
                        template_id="greeting",
                        context=parse_json_object({}),
                        configuration=parse_json_object({"hiddenMagic": True}),
                    )
        finally:
            await server.close()

    asyncio.run(exercise())


def test_snapshot_analysis_and_strict_render_use_identical_resources(tmp_path: Path) -> None:
    async def exercise() -> None:
        server = TestServer(create_app())
        await server.start_server()
        try:
            async with await TemplateServerClient.connect(_descriptor(tmp_path, server)) as client:
                snapshot = TemplateSnapshot(
                    provider=RendererProvider(name="jinja", version=__version__),
                    root="root.j2",
                    resources=(
                        TemplateResource.create(
                            "root.j2",
                            "{% for v in property.enum.values %}{{ v.name.constant }}{% endfor %}",
                        ),
                    ),
                )
                analysis = await client.analyze(TemplateAnalysisRequest(snapshot=snapshot))
                assert analysis.identity == snapshot.identity
                result = await client.render_snapshot(
                    TemplateRenderRequest(
                        request_id="one",
                        snapshot=snapshot,
                        identity=analysis.identity,
                        context=RendererContext(
                            {"property": {"enum": {"values": [{"name": {"constant": "ACTIVE"}}]}}}
                        ),
                    )
                )
                assert result.content == "ACTIVE"
        finally:
            await server.close()

    asyncio.run(exercise())


def test_template_server_reports_why_a_template_failed_over_the_socket(tmp_path: Path) -> None:
    async def exercise() -> None:
        server = TestServer(create_app())
        await server.start_server()
        try:
            async with (
                await TemplateServerClient.connect(_descriptor(tmp_path, server)) as client,
                await client.open_session("jinja-failing-template") as session,
            ):
                await session.put_template("broken", "{{ 1 // 0 }}")
                with pytest.raises(TemplateProtocolError, match="ZeroDivisionError"):
                    await session.render_file(
                        file_id="broken", template_id="broken", context=parse_json_object({})
                    )
        finally:
            await server.close()

    asyncio.run(exercise())
