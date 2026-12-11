from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from dryv.engine.contracts.generation.templates import (
    RendererContext,
    RendererProvider,
    TemplateResource,
    TemplateSnapshot,
)
from dryv.engine.modules.generation.rendering import RendererRequest

from dryv.api.engine import (
    TemplateRendererAdapter,
    TemplateRendererConfigurationError,
    default_template_server_descriptor_paths,
)
from dryv.api.plugins.templates import load_server_descriptors


def test_default_template_servers_are_source_runnable() -> None:
    paths = default_template_server_descriptor_paths()

    assert len(paths) == 1
    assert paths[0].name == "dryv.server.yaml"
    descriptors = {
        descriptor.name: (paths[0], descriptor) for descriptor in load_server_descriptors(paths[0])
    }
    assert set(descriptors) == {"jinja", "handlebars", "liquid", "mustache"}

    jinja_path, jinja = descriptors["jinja"]
    assert jinja.command is not None
    assert jinja.command[:3] == ("uv", "run", "--project")
    jinja_project = (jinja_path.parent / jinja.command[3]).resolve()
    assert (jinja_project / "pyproject.toml").is_file()

    handlebars_path, handlebars = descriptors["handlebars"]
    assert handlebars.command is not None
    assert handlebars.command[0] == "bun"
    handlebars_entrypoint = (handlebars_path.parent / handlebars.command[1]).resolve()
    assert handlebars_entrypoint.is_file()
    assert handlebars_entrypoint.name == "dryv-handlebars.ts"

    liquid_path, liquid = descriptors["liquid"]
    assert liquid.command is not None
    assert liquid.command[0] == "bun"
    liquid_entrypoint = (liquid_path.parent / liquid.command[1]).resolve()
    assert liquid_entrypoint.is_file()
    assert liquid_entrypoint.name == "dryv-liquid.ts"

    mustache_path, mustache = descriptors["mustache"]
    assert mustache.command is not None
    assert mustache.command[0] == "bun"
    mustache_entrypoint = (mustache_path.parent / mustache.command[1]).resolve()
    assert mustache_entrypoint.is_file()
    assert mustache_entrypoint.name == "dryv-mustache.ts"


def test_renderer_adapter_rejects_duplicate_renderer_descriptors(tmp_path: Path) -> None:
    first = tmp_path / "first.yaml"
    second = tmp_path / "second.yaml"
    content = (
        "apiVersion: dryv.server/v1alpha1\n"
        "servers:\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: jinja\n"
        "    url: http://127.0.0.1:8765\n"
    )
    first.write_text(content, encoding="utf-8")
    second.write_text(content, encoding="utf-8")

    with pytest.raises(
        TemplateRendererConfigurationError, match="duplicate template server descriptor"
    ):
        TemplateRendererAdapter.from_descriptor_paths([first, second])


def test_server_registry_expands_multiple_server_descriptors(tmp_path: Path) -> None:
    registry = tmp_path / "dryv.server.yaml"
    registry.write_text(
        "apiVersion: dryv.server/v1alpha1\n"
        "servers:\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: jinja\n"
        "    url: http://127.0.0.1:8765\n"
        "  - kind: DRYV_API_SERVER\n"
        "    name: local\n"
        "    url: http://127.0.0.1:8750\n",
        encoding="utf-8",
    )

    descriptors = load_server_descriptors(registry)

    assert [descriptor.name for descriptor in descriptors] == ["jinja", "local"]


def test_renderer_adapter_ignores_non_template_servers_in_registry(tmp_path: Path) -> None:
    registry = tmp_path / "dryv.server.yaml"
    registry.write_text(
        "apiVersion: dryv.server/v1alpha1\n"
        "servers:\n"
        "  - kind: DRYV_API_SERVER\n"
        "    name: local\n"
        "    url: http://127.0.0.1:8750\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: custom\n"
        "    url: http://127.0.0.1:8799\n",
        encoding="utf-8",
    )

    adapter = TemplateRendererAdapter.from_descriptor_paths([registry])

    assert adapter.renderers == ("custom",)


def test_renderer_adapter_rejects_duplicate_renderer_in_registry(tmp_path: Path) -> None:
    registry = tmp_path / "dryv.server.yaml"
    registry.write_text(
        "apiVersion: dryv.server/v1alpha1\n"
        "servers:\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: jinja\n"
        "    url: http://127.0.0.1:8765\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: jinja\n"
        "    url: http://127.0.0.1:8766\n",
        encoding="utf-8",
    )

    with pytest.raises(
        TemplateRendererConfigurationError, match="duplicate template server descriptor"
    ):
        TemplateRendererAdapter.from_descriptor_paths([registry])


def test_renderer_adapter_rejects_old_single_server_document(tmp_path: Path) -> None:
    descriptor = tmp_path / "dryv.server.yaml"
    descriptor.write_text(
        "apiVersion: dryv.server/v1alpha1\n"
        "kind: TEMPLATE_SERVER\n"
        "name: jinja\n"
        "url: http://127.0.0.1:8765\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="server document must declare servers"):
        TemplateRendererAdapter.from_descriptor_paths([descriptor])


def test_renderer_adapter_rejects_old_registry_kind(tmp_path: Path) -> None:
    descriptor = tmp_path / "dryv.server.yaml"
    descriptor.write_text(
        "apiVersion: dryv.server/v1alpha1\n"
        "kind: SERVER_REGISTRY\n"
        "servers:\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: jinja\n"
        "    url: http://127.0.0.1:8765\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="server registry must not declare kind"):
        TemplateRendererAdapter.from_descriptor_paths([descriptor])


def test_renderer_adapter_rejects_unconfigured_renderer_before_connection(tmp_path: Path) -> None:
    descriptor = tmp_path / "dryv.server.yaml"
    descriptor.write_text(
        "apiVersion: dryv.server/v1alpha1\n"
        "servers:\n"
        "  - kind: TEMPLATE_SERVER\n"
        "    name: jinja\n"
        "    url: http://127.0.0.1:8765\n",
        encoding="utf-8",
    )
    adapter = TemplateRendererAdapter.from_descriptor_paths([descriptor])

    async def exercise() -> None:
        snapshot = TemplateSnapshot(
            provider=RendererProvider(name="handlebars", version="0.0.0"),
            root="demo.hbs",
            resources=(TemplateResource.create("demo.hbs", "hello"),),
        )
        with pytest.raises(TemplateRendererConfigurationError, match="available renderers: jinja"):
            await adapter.render(
                RendererRequest(
                    request_id="render-missing",
                    snapshot=snapshot,
                    identity=snapshot.identity,
                    context=RendererContext({}),
                )
            )

    asyncio.run(exercise())
