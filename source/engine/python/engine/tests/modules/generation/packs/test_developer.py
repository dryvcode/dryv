from __future__ import annotations

import asyncio

import pytest

from dryv.engine.contracts.engine import PackDeveloperRequest, TextFile, VirtualWorkspace
from dryv.engine.runtime import DryvEngine


def _request(manifest: str, *resources: TextFile) -> PackDeveloperRequest:
    return PackDeveloperRequest(
        request_id="pack-dev-1",
        pack_root="pack",
        workspace=VirtualWorkspace(
            files=[
                TextFile(path="pack/dryv.pack.yaml", content=manifest),
                *resources,
            ]
        ),
    )


def test_standalone_raw_pack_validates_against_canonical_ir() -> None:
    request = _request(
        """version: dryv.pack/v1alpha1
key: test.raw
source: templates
info:
  title: Raw
  version: 0.0.1
""",
        TextFile(path="pack/templates/README.md", content="raw resource\n"),
    )

    result = asyncio.run(DryvEngine().validate_pack(request))

    assert result.valid is True
    assert result.pack_key == "test.raw"
    assert result.scenario == "complete"
    assert result.file_count == 1
    assert result.raw_file_count == 1
    assert result.rendered_file_count == 0
    assert result.planned_artifact_count == 1
    assert result.source_byte_count == len("raw resource\n")
    assert len(result.resources) == 1
    assert result.resources[0].path == "README.md"
    assert result.resources[0].output_path == "README.md"
    assert result.resources[0].mode == "raw"
    assert result.resources[0].kind == "text"
    assert result.resources[0].byte_length == len("raw resource\n")


def test_pack_filesystem_diagnostic_carries_source_location() -> None:
    request = _request(
        """version: dryv.pack/v1alpha1
key: test.location
source: templates
info:
  title: Location
  version: 0.0.1
templates:
  model:
    $ref: "#/selections/models"
selections:
  models:
    subject: schema
    scope: each
""",
        TextFile(path="pack/templates/{missing}/model.txt", content="broken\n"),
    )

    result = asyncio.run(DryvEngine().validate_pack(request))

    assert result.valid is False
    diagnostic = next(
        item for item in result.diagnostics if item.code == "pack.source.template_marker_unknown"
    )
    assert diagnostic.location is not None
    assert diagnostic.location.path == "pack/templates/{missing}/model.txt"


def test_rendered_pack_validation_requires_template_server() -> None:
    request = _request(
        """version: dryv.pack/v1alpha1
key: test.rendered
source: templates
info:
  title: Rendered
  version: 0.0.1
plugins:
  - name: jinja
    extensions: [.j2]
selections:
  models:
    subject: schema
    scope: each
templates:
  model:
    $ref: "#/selections/models"
    output:
      name: "$(subject.name.kebab)"
""",
        TextFile(
            path="pack/templates/{model}/$(name).py.j2",
            content="{{ schema.name.pascal }}\n",
        ),
    )

    result = asyncio.run(DryvEngine().validate_pack(request))

    assert result.valid is False
    assert result.rendered_file_count == 1
    assert any(item.code == "pack.renderer_unavailable" for item in result.diagnostics)


@pytest.mark.parametrize("layout", ["inject", "unit"])
def test_developer_fixture_separates_default_and_named_outputs(layout: str) -> None:
    request = _request(
        f"""version: dryv.pack/v1alpha1
key: test.destinations
layout: {layout}
source: templates
info:
  title: Named outputs
  version: "1"
templates:
  default: {{}}
  handlers:
    output: {{ destination: routes }}
  index:
    output: {{ destination: routes }}
  docs:
    output: {{ destination: pack }}
""",
        TextFile(path="pack/templates/{default}/index.txt", content="default"),
        TextFile(path="pack/templates/{handlers}/handlers.txt", content="handlers"),
        TextFile(path="pack/templates/{index}/index.txt", content="index"),
        TextFile(path="pack/templates/{docs}/index.txt", content="docs"),
    )
    validation = asyncio.run(DryvEngine().validate_pack(request))
    assert validation.valid, validation.diagnostics
    assert validation.planned_artifact_count == 4

    proof = asyncio.run(DryvEngine().test_pack(request))
    assert proof.valid, proof.diagnostics
    assert {artifact.path for artifact in proof.artifacts} == {
        "__dryv_developer/output/pack/index.txt",
        "__dryv_developer/output/slots/routes/handlers.txt",
        "__dryv_developer/output/slots/routes/index.txt",
        "__dryv_developer/output/slots/pack/index.txt",
    }
