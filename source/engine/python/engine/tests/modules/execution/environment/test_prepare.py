from __future__ import annotations

from importlib.resources import files
from pathlib import Path

import pytest

from dryv.engine.contracts.authoring import AUTHORING_PROTOCOL_VERSION, AuthorManifest
from dryv.engine.contracts.engine import EngineProject, PrepareRequest, TextFile, VirtualWorkspace
from dryv.engine.contracts.engine.environment import (
    EnvironmentCapabilities,
    EnvironmentReport,
    PackageFact,
    PackageInspectRequirement,
    PackageInstallRequirement,
    ProviderFact,
)
from dryv.engine.modules.execution.environment import prepare_project
from dryv.engine.modules.semantic.loading.backends import BUILTIN_BACKENDS, builtin_author_manifest


def _capabilities() -> EnvironmentCapabilities:
    return EnvironmentCapabilities(
        operations=[
            "package.inspect",
            "package.install",
            "provider.ensure",
            "resource.read",
        ]
    )


def _environment(
    *,
    packages: list[PackageFact] | None = None,
    providers: list[ProviderFact] | None = None,
) -> EnvironmentReport:
    return EnvironmentReport(
        session_id="session-1",
        build_id="build-1",
        capabilities=_capabilities(),
        packages=packages or [],
        providers=providers or [],
    )


def _python_manifest() -> AuthorManifest:
    manifest = builtin_author_manifest("dryv.python")
    assert manifest is not None
    return manifest


_MANIFEST = _python_manifest()


def _author_project(backend: str = "dryv.python") -> EngineProject:
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(
                    path="dryv.yaml",
                    content=f"""version: dryv/v1alpha1
sources:
  authoring:
    model: {{ type: {backend.removeprefix("dryv.")}, path: dryv/contracts, entrypoint: main.py }}
destinations: {{}}
authoring:
  source: {{ $ref: '#/sources/authoring/model' }}
""",
                ),
            ]
        )
    )


def test_serialized_ir_missing_resource_becomes_resource_requirement() -> None:
    project = EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(
                    path="dryv.yaml",
                    content="""version: dryv/v1alpha1
sources:
  authoring:
    ir: { type: ir, path: dryv.ir.yaml }
destinations: {}
authoring:
  source: { $ref: '#/sources/authoring/ir' }
""",
                )
            ]
        )
    )
    request = PrepareRequest(
        request_id="prepare-1",
        project=project,
        environment=_environment(),
    )

    result = prepare_project(request)

    assert result.state == "needs_environment"
    assert result.requirements[0].operation == "resource.read"


def test_authored_source_progresses_from_sdk_fact_to_provider() -> None:
    inspect_request = PrepareRequest(
        request_id="prepare-1",
        project=_author_project(),
        environment=_environment(),
    )
    inspect_result = prepare_project(inspect_request)
    assert inspect_result.requirements[0].operation == "package.inspect"

    author_fact = PackageFact(
        ecosystem=_MANIFEST.author.ecosystem,
        package=_MANIFEST.author.package,
        scope="project",
        installed=True,
        version="0.4.1",
        version_constraint=_MANIFEST.author.versions.supported,
        satisfies_constraint=True,
    )
    provider_request = PrepareRequest(
        request_id="prepare-1",
        project=_author_project(),
        environment=_environment(packages=[author_fact]),
    )
    provider_result = prepare_project(provider_request)
    assert provider_result.requirements[0].operation == "provider.ensure"

    provider_fact = ProviderFact(
        kind="authoring-compiler",
        implementation="dryv.python",
        version=_MANIFEST.compiler.version,
        executable="/home/user/.dryv/providers/python/dryv-py",
        ready=True,
        author_version="0.4.1",
        author_compatibility=_MANIFEST.compiler.author_compatibility,
        author_compatible=True,
    )
    ready_request = PrepareRequest(
        request_id="prepare-1",
        project=_author_project(),
        environment=_environment(packages=[author_fact], providers=[provider_fact]),
    )
    ready_result = prepare_project(ready_request)

    assert ready_result.state == "ready"
    assert ready_result.authoring is not None
    assert ready_result.authoring.source_boundary == "dryv/contracts"
    assert ready_result.authoring.entrypoint == "main.py"
    assert ready_result.authoring.compiler_executable == provider_fact.executable
    assert ready_result.authoring.authoring_protocol_version == AUTHORING_PROTOCOL_VERSION


def test_unknown_author_type_is_blocked_by_usage_validation() -> None:
    result = prepare_project(
        PrepareRequest(
            request_id="prepare-1",
            project=_author_project("dryv.cobol"),
            environment=_environment(),
        )
    )

    assert result.state == "blocked"
    assert result.diagnostics[0].code == "usage.invalid"


@pytest.mark.parametrize("backend", BUILTIN_BACKENDS)
def test_builtin_manifests_match_their_implementations(backend: str) -> None:
    language = backend.removeprefix("dryv.")
    plugin = Path(__file__).parents[7] / "plugins" / "authoring" / language / "dryv.author.yaml"
    bundled = files("dryv.engine.modules.semantic.loading.backends").joinpath(f"{backend}.yaml")

    assert bundled.read_text(encoding="utf-8") == plugin.read_text(encoding="utf-8")


def _two_source_project() -> EngineProject:
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(
                    path="dryv.yaml",
                    content="""version: dryv/v1alpha1
sources:
  authoring:
    model: { type: python, path: dryv/contracts, entrypoint: main.py }
    database: { type: python, path: dryv/contracts, entrypoint: database.py }
  packs:
    local: { path: packs }
destinations:
  generated: { path: src/generated }
authoring:
  source: { $ref: '#/sources/authoring/model' }
packs:
  db:
    source:
      $ref: '#/sources/packs/local'
      path: db
    destination: { $ref: '#/destinations/generated' }
    authoring: { $ref: '#/sources/authoring/database' }
""",
                ),
            ]
        )
    )


def test_prepare_plans_every_referenced_authored_source() -> None:
    author_fact = PackageFact(
        ecosystem=_MANIFEST.author.ecosystem,
        package=_MANIFEST.author.package,
        scope="project",
        installed=True,
        version="0.4.1",
        version_constraint=_MANIFEST.author.versions.supported,
        satisfies_constraint=True,
    )
    provider_fact = ProviderFact(
        kind="authoring-compiler",
        implementation="dryv.python",
        version=_MANIFEST.compiler.version,
        executable="/home/user/.dryv/providers/python/dryv-py",
        ready=True,
        author_version="0.4.1",
        author_compatibility=_MANIFEST.compiler.author_compatibility,
        author_compatible=True,
    )
    result = prepare_project(
        PrepareRequest(
            request_id="prepare-1",
            project=_two_source_project(),
            environment=_environment(packages=[author_fact], providers=[provider_fact]),
        )
    )

    assert result.state == "ready"
    assert result.authoring is not None
    assert result.authoring.entrypoint == "main.py"
    assert set(result.authoring_sources) == {"database"}
    assert result.authoring_sources["database"].entrypoint == "database.py"
    payload = result.model_dump(mode="json", by_alias=True)
    assert "database" in payload["authoringSources"]


def test_package_requirements_name_the_workspace_of_the_authoring_source() -> None:
    """The client installs the author SDK beside the contracts, not at the repository root."""
    inspect = prepare_project(
        PrepareRequest(request_id="p", project=_author_project(), environment=_environment())
    ).requirements[0]
    assert inspect.operation == "package.inspect"
    assert isinstance(inspect, PackageInspectRequirement)
    assert inspect.workspace == "dryv/contracts"

    stale = PackageFact(
        ecosystem=_MANIFEST.author.ecosystem,
        package=_MANIFEST.author.package,
        scope="project",
        installed=False,
        version=None,
        version_constraint=_MANIFEST.author.versions.supported,
        satisfies_constraint=False,
    )
    install = prepare_project(
        PrepareRequest(
            request_id="p", project=_author_project(), environment=_environment(packages=[stale])
        )
    ).requirements[0]
    assert install.operation == "package.install"
    assert isinstance(install, PackageInstallRequirement)
    assert install.workspace == "dryv/contracts"
