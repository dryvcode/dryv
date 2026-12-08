from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from dryv.engine.contracts.engine.environment import (
    EnvironmentCapabilities,
    EnvironmentRequirement,
    EnvironmentTextResource,
    PackageInstallRequirement,
    ProcessSpawnRequirement,
    WorkspaceApplyRequirement,
)


def test_environment_capabilities_are_sorted_and_unique() -> None:
    capabilities = EnvironmentCapabilities(
        operations=["package.install", "provider.ensure", "resource.read"]
    )
    assert capabilities.operations == [
        "package.install",
        "provider.ensure",
        "resource.read",
    ]

    with pytest.raises(ValidationError, match="sorted"):
        EnvironmentCapabilities(operations=["resource.read", "package.install"])


def test_environment_requirements_are_discriminated_typed_shapes() -> None:
    adapter: TypeAdapter[EnvironmentRequirement] = TypeAdapter(EnvironmentRequirement)
    requirement = adapter.validate_python(
        {
            "operation": "package.install",
            "requirementId": "author.sdk.install",
            "reason": "author SDK is required",
            "ecosystem": "pypi",
            "package": "dryv-author",
            "versionConstraint": ">=2 <3",
            "scope": "project",
        }
    )

    assert isinstance(requirement, PackageInstallRequirement)
    assert requirement.approval_required is True


def test_process_spawn_is_structured_not_a_shell_command() -> None:
    requirement = ProcessSpawnRequirement(
        requirement_id="compiler.spawn",
        reason="run selected provider",
        executable="dryv-py",
        arguments=["build", "author.py"],
    )

    assert requirement.executable == "dryv-py"
    assert requirement.arguments == ["build", "author.py"]


def test_workspace_apply_uses_typed_environment_resources() -> None:
    requirement = WorkspaceApplyRequirement(
        requirement_id="workspace.apply.generated",
        reason="apply approved generated output",
        writes=[
            EnvironmentTextResource(
                path="generated/user.py",
                content="class User: pass\n",
            )
        ],
    )

    assert requirement.writes[0].path == "generated/user.py"
