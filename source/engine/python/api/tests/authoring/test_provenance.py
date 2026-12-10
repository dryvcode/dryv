"""A completed authored build keeps its source locations through to the generation trace."""

from __future__ import annotations

import asyncio
import hashlib
import json

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualWorkspace
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.tracing import GenerationTraceRecorder

from dryv.api.authoring import RuntimeAuthoringIngestionAdapter

_USAGE = """version: dryv/v1alpha1
sources:
  authoring:
    main: { type: python, path: contracts, entrypoint: author.py }
  packs:
    local: { path: packs }
authoring: { source: { $ref: "#/sources/authoring/main" } }
destinations:
  out: { path: out }
packs:
  demo:
    source: { $ref: "#/sources/packs/local", path: demo }
    destination: { $ref: "#/destinations/out" }
"""

_PACK = """version: dryv.pack/v1alpha1
key: demo
source: templates
info: { title: Demo, version: "1" }
templates: { all: {} }
"""


def _frames() -> list[str]:
    records = [
        {"kind": "info", "value": {"title": "Demo", "version": "1"}},
        {
            "kind": "group",
            "name": "core",
            "value": {},
            "source": {"path": "contracts/author.py", "line": 7},
        },
    ]
    digest = hashlib.sha256(b"dryv.ir/v1alpha1\ndemo\n")
    for record in records:
        semantic = {key: value for key, value in record.items() if key != "source"}
        digest.update(json.dumps(semantic, sort_keys=True, separators=(",", ":")).encode() + b"\n")
    return [
        json.dumps(frame)
        for frame in (
            {
                "type": "provider-hello",
                "protocol_versions": ["dryv.authoring/v1alpha1"],
                "runtime_ir_versions": ["dryv.ir/v1alpha1"],
            },
            {
                "type": "begin",
                "session_id": "s",
                "protocol_version": "dryv.authoring/v1alpha1",
                "runtime_ir_version": "dryv.ir/v1alpha1",
                "document_key": "demo",
                "author_version": "0.1.0",
                "compiler_version": "0.1.0",
                "author_representation": "v1alpha1",
            },
            {"type": "batch", "session_id": "s", "seq": 1, "items": records},
            {
                "type": "end",
                "session_id": "s",
                "seq": 2,
                "item_count": len(records),
                "digest": f"sha256:{digest.hexdigest()}",
            },
        )
    ]


def test_the_trace_points_at_the_authored_line() -> None:
    runtime = RuntimeAuthoringIngestionAdapter()

    async def build() -> None:
        for frame in _frames():
            await runtime.ingest_frame("s", "b", frame)
        await runtime.finalize("s", "b")

    asyncio.run(build())
    project = runtime.materialize_builds(
        EngineProject(
            workspace=VirtualWorkspace(
                files=[
                    TextFile(path="dryv.yaml", content=_USAGE),
                    TextFile(path="packs/demo/dryv.pack.yaml", content=_PACK),
                    TextFile(path="packs/demo/templates/{all}/all.txt", content="all"),
                ]
            )
        ),
        "s",
        "b",
    )
    plan = plan_project(project)
    assert plan.success, plan.diagnostics

    recorder = GenerationTraceRecorder(project, plan)
    provenance = {item.ref: item for item in recorder.finish().authoring_provenance}

    group = provenance["#/groups/core"]
    assert group.available and group.location is not None
    assert (group.location.path, group.location.line) == ("contracts/author.py", 7)
