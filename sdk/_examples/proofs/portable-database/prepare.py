"""Generate and compile an existing Python SDK from the shared cross-backend domain fixture."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from dryv.engine.contracts.engine import (
    EngineProject,
    GeneratedTextArtifact,
    GenerateRequest,
    TextFile,
    VirtualWorkspace,
)
from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
    TemplateRenderRequest,
    TemplateRenderResult,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.schemas import StorageView
from dryv.engine.contracts.semantic.foundation.refs import QueryRef
from dryv.engine.modules.semantic.loading import load
from dryv.engine.runtime import create_engine
from dryv.api.plugins.templates import parse_json_object
from dryv.templating.jinja.rendering.analysis import analyze_snapshot, compiled_template
from dryv.templating.jinja.rendering.context import JsonObjectView

ROOT = Path(__file__).resolve().parents[4]


class LocalRenderer:
    async def provider(self, renderer: str) -> RendererProvider:
        return RendererProvider(name=renderer, version="0.1.0")

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        return analyze_snapshot(request.snapshot)

    async def render(self, request: TemplateRenderRequest) -> TemplateRenderResult:
        return TemplateRenderResult(
            request_id=request.request_id,
            identity=request.identity,
            content=compiled_template(request.snapshot).render(
                JsonObjectView(parse_json_object(request.context.root))
            ),
        )


async def prepare(destination: Path) -> None:
    sdk = ROOT.parent / "packs/packs/unit/clients/python-client-sdk"
    fixture = ROOT / "sdk/_examples/packs/nestjs-execution/tests/fixture/dryv.ir.yaml"
    usage = """version: dryv/v1alpha1
sources:
  authoring:
    ir: {type: ir, path: dryv.ir.yaml}
  packs:
    sdk: {path: packs/sdk}
authoring: {source: {$ref: '#/sources/authoring/ir'}}
destinations:
  sdk: {path: sdk}
packs:
  sdk:
    source: {$ref: '#/sources/packs/sdk', path: .}
    destination: {$ref: '#/destinations/sdk'}
"""
    files = [
        TextFile(path="dryv.yaml", content=usage),
        TextFile(path="dryv.ir.yaml", content=fixture.read_text()),
    ]
    for file in sorted(sdk.rglob("*")):
        if file.is_file():
            files.append(
                TextFile(
                    path="packs/sdk/" + file.relative_to(sdk).as_posix(),
                    content=file.read_text(),
                )
            )
    project = EngineProject(workspace=VirtualWorkspace(files=[*files]))
    engine = create_engine(LocalRenderer())
    first = await engine.generate(
        GenerateRequest(request_id="portable-python", project=project)
    )
    if not first.success:
        raise ValueError("; ".join(item.message for item in first.diagnostics))
    second = await engine.generate(
        GenerateRequest(request_id="portable-python-repeat", project=project)
    )
    first_files = {
        artifact.path: artifact.content
        for artifact in first.artifacts
        if isinstance(artifact, GeneratedTextArtifact)
    }
    second_files = {
        artifact.path: artifact.content
        for artifact in second.artifacts
        if isinstance(artifact, GeneratedTextArtifact)
    }
    if not second.success or first_files != second_files:
        raise ValueError("Python contract regeneration is not deterministic")
    for name, content in first_files.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    (destination / "evidence.json").write_text(
        json.dumps({"files": len(first_files), "deterministic": True}, indent=2) + "\n"
    )
    print(f"Generated {len(first_files)} deterministic Python SDK artifacts")


async def prepare_objects(destination: Path) -> None:
    fixture = load(
        ROOT / "sdk/_examples/packs/nestjs-execution/tests/fixture/dryv.ir.yaml"
    )
    if not isinstance(fixture, DryvIR):
        raise TypeError("Expected canonical domain fixture")
    fixture.schemas["Item"] = fixture.schemas["Item"].model_copy(
        update={
            "views": {
                "AllItems": StorageView(
                    query=QueryRef(ref="#/queries/ItemTree"), lifecycle="objects"
                ),
                "ItemSnapshot": StorageView(
                    query=QueryRef(ref="#/queries/ItemTree"),
                    lifecycle="objects",
                    materialized=True,
                ),
            }
        }
    )
    for backend in ("postgresql", "mongodb"):
        pack = ROOT / f"sdk/_examples/packs/{backend}-objects"
        usage = f"""version: dryv/v1alpha1
sources:
  authoring:
    ir: {{type: ir, path: dryv.ir.yaml}}
  packs:
    objects: {{path: packs/objects}}
authoring: {{source: {{$ref: '#/sources/authoring/ir'}}}}
stores:
  main: {{driver: {backend}, database: proof, runtime_env: DB, admin_env: ADMIN}}
destinations:
  objects: {{path: {backend}}}
packs:
  objects:
    store: {{$ref: '#/stores/main'}}
    source: {{$ref: '#/sources/packs/objects', path: .}}
    destination: {{$ref: '#/destinations/objects'}}
"""
        files = [
            TextFile(path="dryv.yaml", content=usage),
            TextFile(
                path="dryv.ir.yaml",
                content=fixture.model_dump_json(by_alias=True, exclude_unset=True),
            ),
        ]
        files.extend(
            TextFile(
                path="packs/objects/" + path.relative_to(pack).as_posix(),
                content=path.read_text(),
            )
            for path in sorted(pack.rglob("*"))
            if path.is_file()
        )
        project = EngineProject(workspace=VirtualWorkspace(files=[*files]))
        engine = create_engine(LocalRenderer())
        artifacts: dict[str, str] | None = None
        for repeat in range(2):
            result = await engine.generate(
                GenerateRequest(request_id=f"{backend}-{repeat}", project=project)
            )
            if not result.success:
                raise ValueError("; ".join(item.message for item in result.diagnostics))
            rendered = {
                item.path: item.content
                for item in result.artifacts
                if isinstance(item, GeneratedTextArtifact)
            }
            if artifacts is not None and artifacts != rendered:
                raise ValueError("Object regeneration is not deterministic")
            artifacts = rendered
        for name, content in (artifacts or {}).items():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
        print(
            f"Generated {len(artifacts or {})} deterministic {backend} object artifacts"
        )


async def main(destination: Path) -> None:
    await prepare(destination)
    await prepare_objects(destination)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]).resolve()))
