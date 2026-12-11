from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from dryv.engine.contracts.engine import (
    BinaryFile,
    DeletedArtifact,
    EngineCapabilities,
    EngineProject,
    GeneratedArtifact,
    GeneratedBinaryArtifact,
    GeneratedTextArtifact,
    GenerateRequest,
    PlanRequest,
    TextFile,
    ValidateRequest,
    VirtualWorkspace,
)


def _workspace() -> VirtualWorkspace:
    return VirtualWorkspace(
        files=[
            TextFile(
                path="dryv.yaml",
                content="version: dryv/v1alpha1\nsource:\n  type: ir\n  path: dryv.ir.yaml\n",
            ),
            TextFile(path="dryv.ir.yaml", content="version: dryv.ir/v1alpha1\n"),
            BinaryFile(path="assets/logo.bin", content=b"dryv"),
        ]
    )


def test_engine_project_uses_virtual_workspace_entrypoint() -> None:
    project = EngineProject(workspace=_workspace())

    assert project.entrypoint == "dryv.yaml"
    assert len(project.workspace.files) == 3


def test_virtual_workspace_rejects_duplicate_paths() -> None:
    with pytest.raises(ValidationError, match="duplicate logical paths"):
        VirtualWorkspace(
            files=[
                TextFile(path="dryv.yaml", content="one"),
                TextFile(path="dryv.yaml", content="two"),
            ]
        )


def test_virtual_files_reject_workspace_escape_paths() -> None:
    with pytest.raises(ValidationError, match="traverse"):
        TextFile(path="../dryv.yaml", content="invalid")


def test_engine_project_requires_entrypoint_file() -> None:
    with pytest.raises(ValidationError, match="does not contain engine project entrypoint"):
        EngineProject(
            entrypoint="dryv.yaml",
            workspace=VirtualWorkspace(files=[TextFile(path="other.yaml", content="")]),
        )


def test_engine_project_requires_text_entrypoint() -> None:
    with pytest.raises(ValidationError, match="must be a text file"):
        EngineProject(
            workspace=VirtualWorkspace(
                files=[BinaryFile(path="dryv.yaml", content=b"not a document")]
            )
        )


def test_requests_are_distinct_typed_operations() -> None:
    project = EngineProject(workspace=_workspace())

    validate = ValidateRequest(request_id="validate-1", project=project)
    plan = PlanRequest(request_id="plan-1", project=project)
    generate = GenerateRequest(request_id="generate-1", project=project)

    assert validate.operation == "validate"
    assert plan.operation == "plan"
    assert generate.operation == "generate"


def test_generated_artifacts_are_discriminated_known_shapes() -> None:
    adapter: TypeAdapter[GeneratedArtifact] = TypeAdapter(GeneratedArtifact)

    text = adapter.validate_python(
        {
            "kind": "text",
            "id": "artifact:python-types:schema",
            "pack": "python-types",
            "artifact": "schema",
            "path": "src/generated/user.py",
            "role": "type",
            "content": "class User:\n    pass\n",
        }
    )
    binary = GeneratedBinaryArtifact(
        id="artifact:assets:bundle",
        pack="assets",
        artifact="bundle",
        path="assets/generated.bin",
        role="asset",
        content=b"binary",
    )
    deleted = DeletedArtifact(
        id="artifact:python-types:schema-old",
        pack="python-types",
        artifact="schema",
        path="src/generated/old.py",
        role="stale",
    )

    assert isinstance(text, GeneratedTextArtifact)
    assert text.pack == "python-types"
    assert text.artifact == "schema"
    assert isinstance(binary, GeneratedBinaryArtifact)
    assert deleted.action == "delete"


def test_engine_capabilities_advertise_product_workflows() -> None:
    capabilities = EngineCapabilities(engine_version="0.1.0")

    assert capabilities.workflows == [
        "project.validate",
        "project.plan",
        "project.generate",
    ]
    assert capabilities.operations == ["prepare", "validate", "plan", "generate"]
