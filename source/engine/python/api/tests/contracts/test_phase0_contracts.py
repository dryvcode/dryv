from __future__ import annotations

import unittest

from dryv.engine.contracts.engine import (
    AuthorDeveloperRequest,
    AuthorDeveloperResult,
    AuthorDeveloperTestResult,
    ContextCatalog,
    ContextPathResult,
    PackDeveloperRequest,
    PackDeveloperResult,
    PackDeveloperTestResult,
)
from dryv.engine.contracts.semantic import DryvIR

from dryv.api import (
    CONTRACT_VERSION,
    Diagnostic,
    EngineCapabilities,
    EnginePort,
    EngineProject,
    GeneratedTextArtifact,
    GenerateRequest,
    GenerationEvent,
    GenerationResult,
    PlannedArtifact,
    PlannedArtifactTrace,
    PlanRequest,
    PlanResult,
    PrepareRequest,
    PrepareResult,
    RenderRequest,
    RenderResult,
    TextFile,
    ValidateRequest,
    ValidationResult,
    VirtualWorkspace,
)
from dryv.api.contracts import JsonField, JsonObject


def project() -> EngineProject:
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(
                    path="dryv.yaml",
                    content=("version: dryv/v1alpha1\nsource:\n  type: ir\n  path: dryv.ir.yaml\n"),
                ),
                TextFile(
                    path="dryv.ir.yaml",
                    content=(
                        "version: dryv.ir/v1alpha1\n"
                        "key: example\n"
                        "info:\n"
                        "  title: Example\n"
                        "  version: v1\n"
                    ),
                ),
            ]
        )
    )


class FixtureEngine:
    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(engine_version="fixture")

    def context_catalog(self) -> ContextCatalog:
        return ContextCatalog(roots=[], types=[])

    def context_path(self, path: str) -> ContextPathResult:
        return ContextPathResult()

    async def prepare(self, request: PrepareRequest) -> PrepareResult:
        return PrepareResult(request_id=request.request_id, state="ready")

    async def validate_pack(self, request: PackDeveloperRequest) -> PackDeveloperResult:
        return PackDeveloperResult(
            request_id=request.request_id,
            valid=True,
            scenario=request.scenario,
        )

    async def test_pack(self, request: PackDeveloperRequest) -> PackDeveloperTestResult:
        return PackDeveloperTestResult(
            request_id=request.request_id,
            valid=True,
            scenario=request.scenario,
        )

    def validate_author(self, request: AuthorDeveloperRequest) -> AuthorDeveloperResult:
        return AuthorDeveloperResult(request_id=request.request_id, valid=True)

    def test_author_document(
        self,
        request_id: str,
        document: DryvIR,
        *,
        scenario: str = "complete",
    ) -> AuthorDeveloperTestResult:
        del document
        digest = "sha256:fixture"
        return AuthorDeveloperTestResult(
            request_id=request_id,
            valid=True,
            scenario=scenario,
            expected_digest=digest,
            actual_digest=digest,
        )

    async def validate(self, request: ValidateRequest) -> ValidationResult:
        return ValidationResult(request_id=request.request_id, valid=True)

    async def plan(self, request: PlanRequest) -> PlanResult:
        return PlanResult(
            request_id=request.request_id,
            success=True,
            artifacts=[
                PlannedArtifact(
                    id="artifact:types:user",
                    pack="types",
                    pack_key="types",
                    template="user",
                    source="templates/user.ts",
                    path="generated/user.ts",
                    mode="raw",
                    trace=PlannedArtifactTrace(
                        pack_activation="types",
                        pack_key="types",
                        template="user",
                        source="templates/user.ts",
                    ),
                )
            ],
        )

    async def generate(self, request: GenerateRequest) -> GenerationResult:
        return GenerationResult(
            request_id=request.request_id,
            success=True,
            artifacts=[
                GeneratedTextArtifact(
                    id="artifact:types:user",
                    pack="types",
                    artifact="user",
                    path="generated/user.ts",
                    role="type",
                    content="export interface User {}\n",
                )
            ],
        )


class Phase0ContractTests(unittest.TestCase):
    def test_virtual_workspace_requires_portable_relative_paths(self) -> None:
        workspace = VirtualWorkspace(
            files=[TextFile(path="templates/user.ts.hbs", content="{{ name }}")]
        )
        self.assertEqual(workspace.files[0].path, "templates/user.ts.hbs")

        with self.assertRaises(ValueError):
            TextFile(path="/tmp/user.ts.hbs", content="")
        with self.assertRaises(ValueError):
            TextFile(path="../user.ts.hbs", content="")
        with self.assertRaises(ValueError):
            TextFile(path=r"templates\user.ts.hbs", content="")

    def test_engine_requests_share_one_typed_project(self) -> None:
        engine_project = project()

        validate = ValidateRequest(request_id="validate-1", project=engine_project)
        plan = PlanRequest(request_id="plan-1", project=engine_project)
        generate = GenerateRequest(request_id="generate-1", project=engine_project)

        self.assertEqual(validate.project, engine_project)
        self.assertEqual(plan.project, engine_project)
        self.assertEqual(generate.project, engine_project)

    def test_render_request_uses_typed_json_contracts(self) -> None:
        context = JsonObject((JsonField("name", "User"),))
        request = RenderRequest(
            request_id="render-1",
            renderer="jinja",
            template=TextFile(
                path="templates/user.py.j2",
                content="class {{ name }}:\n    pass\n",
            ),
            context=context,
        )

        self.assertEqual(request.contract_version, CONTRACT_VERSION)
        self.assertEqual(request.renderer, "jinja")
        self.assertEqual(request.context, context)

    def test_render_result_preserves_diagnostics_and_correlation(self) -> None:
        result = RenderResult(
            request_id="render-1",
            renderer="jinja",
            renderer_version="3.1",
            diagnostics=(
                Diagnostic(
                    severity="warning",
                    code="render.example",
                    message="example warning",
                    source="jinja",
                ),
            ),
            content="class User:\n    pass\n",
        )

        self.assertEqual(result.request_id, "render-1")
        self.assertEqual(result.diagnostics[0].code, "render.example")

    def test_generation_events_accept_canonical_generated_artifacts(self) -> None:
        artifact = GeneratedTextArtifact(
            id="artifact:types:user",
            pack="types",
            artifact="user",
            path="src/user.ts",
            role="type",
            content="export interface User {}\n",
        )
        GenerationEvent(request_id="build-1", sequence=0, kind="started")
        GenerationEvent(
            request_id="build-1",
            sequence=1,
            kind="progress",
            progress=0.5,
        )
        GenerationEvent(
            request_id="build-1",
            sequence=2,
            kind="artifact",
            artifact=artifact,
        )

        with self.assertRaises(ValueError):
            GenerationEvent(request_id="build-1", sequence=3, kind="artifact")

    def test_fixture_engine_satisfies_public_engine_port(self) -> None:
        self.assertIsInstance(FixtureEngine(), EnginePort)


if __name__ == "__main__":
    unittest.main()
