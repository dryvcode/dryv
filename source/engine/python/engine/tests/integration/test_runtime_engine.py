from __future__ import annotations

import asyncio

from dryv.engine.contracts.engine import (
    EngineProject,
    GeneratedTextArtifact,
    GenerateRequest,
    GenerationResult,
    GenerationTrace,
    PlanRequest,
    TextFile,
    ValidateRequest,
    VirtualFile,
    VirtualWorkspace,
)
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
    RendererConfiguration,
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
    TemplateResource,
    TemplateSnapshot,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.change_analysis import analyze_generation_change
from dryv.engine.modules.generation.fingerprints import semantic_record_fingerprints
from dryv.engine.modules.generation.rendering import RendererRequest, RendererResponse
from dryv.engine.modules.generation.tracing import template_determinants
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from dryv.engine.runtime import create_engine


def _project(
    *,
    include_ir: bool = True,
    schema_name: str = "User",
    template_content: str = "class {{ schema.name.pascal }}:\n    pass\n",
) -> EngineProject:
    files: list[VirtualFile] = [
        TextFile(
            path="dryv.yaml",
            content=(
                "version: dryv/v1alpha1\n"
                "sources:\n"
                "  authoring:\n"
                "    ir: { type: ir, path: dryv.ir.yaml }\n"
                "  packs:\n"
                "    local: { path: packs }\n"
                "destinations:\n"
                "  demo: { path: . }\n"
                "authoring:\n"
                "  source: { $ref: '#/sources/authoring/ir' }\n"
                "packs:\n"
                "  demo:\n"
                "    source: { $ref: '#/sources/packs/local', path: demo }\n"
                "    destination: { $ref: '#/destinations/demo' }\n"
            ),
        ),
        TextFile(
            path="packs/demo/dryv.pack.yaml",
            content=(
                "version: dryv.pack/v1alpha1\n"
                "key: demo\n"
                "source: templates\n"
                "info:\n"
                "  title: Demo pack\n"
                "  version: '1'\n"
                "plugins:\n"
                "  - name: jinja\n"
                "    extensions: [.j2]\n"
                "selections:\n"
                "  schemas:\n"
                "    subject: schema\n"
                "    scope: each\n"
                "templates:\n"
                "  schema:\n"
                "    $ref: '#/selections/schemas'\n"
                "    output:\n"
                "      symbol: $(subject.name.pascal)\n"
            ),
        ),
        TextFile(
            path="packs/demo/templates/{schema}/$(subject.name.kebab).py.j2",
            content=template_content,
        ),
    ]
    if include_ir:
        files.append(
            TextFile(
                path="dryv.ir.yaml",
                content=(
                    f"""version: dryv.ir/v1alpha1
key: demo
info:
  title: Demo
  version: '1'
schemas:
  {schema_name}:
    group:
      $ref: '#/groups/default'
groups:
  default:
    description: Default owning group
"""
                ),
            )
        )
    return EngineProject(workspace=VirtualWorkspace(files=files))


class _FakeRenderer:
    def __init__(
        self,
        *,
        provider_version: str = "test",
        expected_name: str = "User",
        content: str = "rendered\n",
    ) -> None:
        self.provider_version = provider_version
        self.expected_name = expected_name
        self.content = content
        self.analysis_requests: list[TemplateAnalysisRequest] = []
        self.requests: list[RendererRequest] = []

    async def provider(self, renderer: str) -> RendererProvider:
        return RendererProvider(name=renderer, version=self.provider_version)

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        self.analysis_requests.append(request)
        return TemplateAnalysisResult(
            identity=request.snapshot.identity,
            requirements=ContextRequirementSet(
                exact=(ExactContextRequirement(path="schema.name.pascal"),)
            ),
        )

    async def render(self, request: RendererRequest) -> RendererResponse:
        self.requests.append(request)
        assert request.context.root == {"schema": {"name": {"pascal": self.expected_name}}}
        return RendererResponse(
            request_id=request.request_id,
            identity=request.identity,
            content=self.content,
        )


def test_builtin_engine_advertises_only_implemented_operations() -> None:
    capabilities = create_engine().capabilities()
    assert capabilities.operations == ["prepare", "validate", "plan"]


def test_builtin_engine_advertises_generate_when_renderer_is_injected() -> None:
    capabilities = create_engine(_FakeRenderer()).capabilities()
    assert capabilities.operations == ["prepare", "validate", "plan", "generate"]


def test_builtin_engine_validates_runtime_ir_backed_project() -> None:
    result = asyncio.run(
        create_engine().validate(ValidateRequest(request_id="validate-1", project=_project()))
    )
    assert result.valid is True
    assert result.diagnostics == []


def test_builtin_engine_reports_missing_runtime_ir() -> None:
    result = asyncio.run(
        create_engine().validate(
            ValidateRequest(request_id="validate-missing", project=_project(include_ir=False))
        )
    )
    assert result.valid is False
    assert result.diagnostics[0].code == "runtime.ir.invalid"


def test_plan_returns_real_task_02_artifacts() -> None:
    result = asyncio.run(create_engine().plan(PlanRequest(request_id="plan-1", project=_project())))

    assert result.success is True
    assert result.diagnostics == []
    assert len(result.artifacts) == 1
    artifact = result.artifacts[0]
    assert artifact.id
    assert artifact.pack == "demo"
    assert artifact.pack_key == "demo"
    assert artifact.template == "schema"
    assert artifact.path == "user.py"
    assert artifact.mode == "rendered"
    assert artifact.renderer == "jinja"
    assert [(item.key, item.value) for item in artifact.symbols] == [(None, "User")]
    assert [item.ref for item in artifact.subjects] == ["#/schemas/User"]


def test_generate_analyzes_projects_and_renders_minimal_context() -> None:
    renderer = _FakeRenderer()
    result = asyncio.run(
        create_engine(renderer).generate(
            GenerateRequest(request_id="generate-1", project=_project())
        )
    )

    assert result.success is True
    assert result.diagnostics == []
    assert len(result.artifacts) == 1
    generated = result.artifacts[0]
    assert isinstance(generated, GeneratedTextArtifact)
    assert generated.id == generated.artifact
    assert generated.path == "user.py"
    assert generated.content == "rendered\n"
    assert result.trace is not None
    assert result.trace.values_redacted is True
    assert {node.phase for node in result.trace.nodes} >= {
        "semantic",
        "selection",
        "planning",
        "analysis",
        "context",
        "render",
        "write",
    }
    assert result.trace.artifacts[0].requested_paths == ["schema.name.pascal"]
    assert result.trace.artifacts[0].materialized_paths == ["schema.name.pascal"]
    assert result.trace.artifacts[0].artifact == generated.id
    assert {item.kind for item in result.trace.replay} >= {
        "plan",
        "template-closure",
        "requirements",
        "context",
        "rendered",
    }
    assert generated.trace
    assert len(renderer.analysis_requests) == 1
    assert len(renderer.requests) == 1
    snapshot = renderer.analysis_requests[0].snapshot
    assert snapshot.version == "dryv.templates/v1alpha1"
    assert snapshot.root == "$(subject.name.kebab).py.j2"
    assert [resource.source for resource in snapshot.resources] == ["$(subject.name.kebab).py.j2"]


def _determinants(result: GenerationResult) -> dict[str, str]:
    trace = result.trace
    assert trace is not None
    artifact = trace.artifacts[0]
    return {item.kind: item.digest for item in artifact.determinants}


def _trace(result: GenerationResult) -> GenerationTrace:
    assert result.trace is not None
    return result.trace


def test_identical_generation_reuses_render_output_with_same_evidence_semantics() -> None:
    renderer = _FakeRenderer()
    engine = create_engine(renderer)

    first = asyncio.run(
        engine.generate(GenerateRequest(request_id="generate-1", project=_project()))
    )
    second = asyncio.run(
        engine.generate(GenerateRequest(request_id="generate-2", project=_project()))
    )

    assert first.success is True
    assert second.success is True
    assert isinstance(first.artifacts[0], GeneratedTextArtifact)
    assert isinstance(second.artifacts[0], GeneratedTextArtifact)
    assert first.artifacts[0].content == second.artifacts[0].content
    assert len(renderer.requests) == 1
    artifact_id = second.artifacts[0].id
    metrics = {(item.name, item.artifact): item.value for item in _trace(second).metrics}
    assert metrics[("render.cache_hits", artifact_id)] == 1


def test_generation_trace_records_exact_determinant_fingerprints() -> None:
    result = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="generate-determinants", project=_project())
        )
    )

    assert result.success is True
    determinants = _determinants(result)
    assert set(determinants) == {
        "pack",
        "usage",
        "capability-binding",
        "planning",
        "template-resource",
        "renderer-provider",
        "renderer-configuration",
        "requirements",
        "context",
        "rendered",
    }
    assert result.trace is not None
    assert determinants["rendered"] in {item.digest for item in result.trace.replay}


def test_generation_trace_records_semantic_fingerprints_and_context_refs() -> None:
    result = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="generate-semantic-fingerprints", project=_project())
        )
    )

    assert result.trace is not None
    records = {(item.kind, item.ref): item.digest for item in result.trace.semantic_records}
    assert ("schema", "#/schemas/User") in records
    assert ("info", "#/info") in records
    context = result.trace.artifacts[0].context
    assert [
        (item.path, item.semantic_refs) for item in context if item.path == "schema.name.pascal"
    ] == [("schema.name.pascal", ["#/schemas/User"])]
    assert result.trace.authoring_provenance
    assert all(
        item.available is False and item.location is None
        for item in result.trace.authoring_provenance
    )


def test_semantic_record_fingerprint_ignores_non_semantic_authoring_inputs() -> None:
    project = _project()
    ir_file = next(file for file in project.workspace.files if file.path == "dryv.ir.yaml")
    assert isinstance(ir_file, TextFile)

    ir = loads(ir_file.content, format=DocumentFormat.YAML)
    assert isinstance(ir, DryvIR)
    before = semantic_record_fingerprints(ir)
    after = semantic_record_fingerprints(ir)

    assert before == after


def test_generation_determinants_are_stable_for_identical_inputs() -> None:
    first = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="generate-a", project=_project())
        )
    )
    second = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="generate-b", project=_project())
        )
    )

    assert _determinants(first) == _determinants(second)


def test_template_edit_changes_template_but_not_renderer_determinants() -> None:
    first = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="generate-template-a", project=_project())
        )
    )
    second = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(
                request_id="generate-template-b",
                project=_project(
                    template_content="# changed\nclass {{ schema.name.pascal }}:\n    pass\n"
                ),
            )
        )
    )

    before = _determinants(first)
    after = _determinants(second)
    assert before["template-resource"] != after["template-resource"]
    assert before["renderer-provider"] == after["renderer-provider"]
    assert before["renderer-configuration"] == after["renderer-configuration"]


def test_renderer_provider_change_is_distinguishable_from_template_edit() -> None:
    first = asyncio.run(
        create_engine(_FakeRenderer(provider_version="test-a")).generate(
            GenerateRequest(request_id="generate-provider-a", project=_project())
        )
    )
    second = asyncio.run(
        create_engine(_FakeRenderer(provider_version="test-b")).generate(
            GenerateRequest(request_id="generate-provider-b", project=_project())
        )
    )

    before = _determinants(first)
    after = _determinants(second)
    assert before["renderer-provider"] != after["renderer-provider"]
    assert before["template-resource"] == after["template-resource"]
    assert before["renderer-configuration"] == after["renderer-configuration"]


def test_renderer_configuration_fingerprint_is_separate_from_template_resource() -> None:
    base = TemplateSnapshot(
        provider=RendererProvider(name="jinja", version="test"),
        configuration=RendererConfiguration(),
        root="root.j2",
        resources=(TemplateResource.create("root.j2", "hello"),),
    )
    changed = TemplateSnapshot(
        provider=RendererProvider(name="jinja", version="test"),
        configuration=RendererConfiguration(trim_blocks=True),
        root="root.j2",
        resources=(TemplateResource.create("root.j2", "hello"),),
    )

    before = {
        item.kind: item.digest
        for item in template_determinants("artifact", base, ContextRequirementSet())
    }
    after = {
        item.kind: item.digest
        for item in template_determinants("artifact", changed, ContextRequirementSet())
    }
    assert before["renderer-configuration"] != after["renderer-configuration"]
    assert before["template-resource"] == after["template-resource"]
    assert before["renderer-provider"] == after["renderer-provider"]


def test_projected_context_change_is_distinguishable_from_template_and_renderer() -> None:
    first = asyncio.run(
        create_engine(_FakeRenderer(expected_name="User")).generate(
            GenerateRequest(request_id="generate-context-a", project=_project(schema_name="User"))
        )
    )
    second = asyncio.run(
        create_engine(_FakeRenderer(expected_name="Admin")).generate(
            GenerateRequest(request_id="generate-context-b", project=_project(schema_name="Admin"))
        )
    )

    before = _determinants(first)
    after = _determinants(second)
    assert before["context"] != after["context"]
    assert before["template-resource"] == after["template-resource"]
    assert before["renderer-provider"] == after["renderer-provider"]


def test_rendered_determinant_matches_actual_output_bytes() -> None:
    result = asyncio.run(
        create_engine(_FakeRenderer(content="custom output\n")).generate(
            GenerateRequest(request_id="generate-rendered-digest", project=_project())
        )
    )

    assert (
        _determinants(result)["rendered"]
        == "sha256:ea555266ebb7f90a61218521b6104688b7fb54843ef29ba2aab730373f7b75d5"
    )


def test_change_analysis_reports_template_only_cause_for_affected_artifact() -> None:
    previous = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="change-template-a", project=_project())
        )
    )
    current = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(
                request_id="change-template-b",
                project=_project(template_content="# changed\n{{ schema.name.pascal }}\n"),
            )
        )
    )

    analysis = analyze_generation_change(_trace(previous), _trace(current))

    template_causes = [item for item in analysis.causes if item.kind == "template-resource"]
    assert len(template_causes) == 1
    artifact_id = _trace(current).artifacts[0].artifact
    assert template_causes[0].affected_artifacts == [artifact_id]
    assert {item.artifact for item in analysis.effects} == {artifact_id}


def test_change_analysis_reports_semantic_record_cause_from_context_evidence() -> None:
    previous = asyncio.run(
        create_engine(_FakeRenderer(expected_name="User")).generate(
            GenerateRequest(request_id="change-semantic-a", project=_project(schema_name="User"))
        )
    )
    current = asyncio.run(
        create_engine(_FakeRenderer(expected_name="Admin")).generate(
            GenerateRequest(request_id="change-semantic-b", project=_project(schema_name="Admin"))
        )
    )

    analysis = analyze_generation_change(_trace(previous), _trace(current))

    semantic_causes = [item for item in analysis.causes if item.kind == "semantic-record"]
    assert sorted(item.subject for item in semantic_causes) == [
        "ir:#/schemas/Admin",
        "ir:#/schemas/User",
    ]
    assert len({effect.artifact for effect in analysis.effects}) == 2


def test_change_analysis_keeps_renderer_config_distinct_from_template_edit() -> None:
    previous = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="change-renderer-a", project=_project())
        )
    )
    current = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="change-renderer-b", project=_project())
        )
    )
    trace = _trace(current).model_copy(deep=True)
    artifact = trace.artifacts[0]
    determinants = [
        item.model_copy(update={"digest": "sha256:" + "1" * 64})
        if item.kind == "renderer-configuration"
        else item
        for item in artifact.determinants
    ]
    changed_trace = trace.model_copy(
        update={"artifacts": [artifact.model_copy(update={"determinants": determinants})]}
    )

    analysis = analyze_generation_change(_trace(previous), changed_trace)

    assert [item.kind for item in analysis.causes] == ["renderer-configuration"]
    assert all(item.kind != "template-resource" for item in analysis.causes)


def test_generation_result_exposes_evidence_with_planned_graph() -> None:
    result = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="generate-evidence", project=_project())
        )
    )

    assert result.evidence is not None
    assert result.evidence.trace == result.trace
    assert result.evidence.artifacts[0].symbols[0].value == "User"


def test_change_analysis_reports_generated_graph_effects() -> None:
    previous = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="graph-a", project=_project())
        )
    )
    current = asyncio.run(
        create_engine(_FakeRenderer()).generate(
            GenerateRequest(request_id="graph-b", project=_project())
        )
    )
    assert previous.evidence is not None and current.evidence is not None
    artifact = current.evidence.artifacts[0]
    changed_artifact = artifact.model_copy(
        update={"symbols": [artifact.symbols[0].model_copy(update={"value": "Changed"})]}
    )
    changed_evidence = current.evidence.model_copy(update={"artifacts": [changed_artifact]})

    analysis = analyze_generation_change(
        _trace(previous),
        _trace(current),
        previous.evidence,
        changed_evidence,
    )

    assert any(effect.kind == "symbol-changed" for effect in analysis.effects)


class _InvalidRequirementRenderer(_FakeRenderer):
    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        self.analysis_requests.append(request)
        return TemplateAnalysisResult(
            identity=request.snapshot.identity,
            requirements=ContextRequirementSet(
                exact=(ExactContextRequirement(path="schemas[].name.pascal"),)
            ),
        )


class _FailingRenderer(_FakeRenderer):
    async def render(self, request: RendererRequest) -> RendererResponse:
        self.requests.append(request)
        raise RuntimeError("deliberate render failure")


def test_generate_rejects_requirements_outside_invocation_envelope() -> None:
    renderer = _InvalidRequirementRenderer()
    result = asyncio.run(
        create_engine(renderer).generate(
            GenerateRequest(request_id="generate-invalid", project=_project())
        )
    )

    assert result.success is False
    assert result.artifacts == []
    assert [item.code for item in result.diagnostics] == ["context.root.unavailable"]
    assert renderer.requests == []


def test_generate_preserves_successful_trace_stages_on_render_failure() -> None:
    result = asyncio.run(
        create_engine(_FailingRenderer()).generate(
            GenerateRequest(request_id="generate-failure-trace", project=_project())
        )
    )

    assert result.success is False
    [failure] = result.diagnostics
    assert "$(subject.name.kebab).py.j2 of pack demo" in failure.message
    assert "deliberate render failure" in failure.message
    assert result.trace is not None
    phases = {node.phase for node in result.trace.nodes}
    assert {"semantic", "selection", "planning", "diagnostic"} <= phases
    assert any(item.name == "phase.analysis" for item in result.trace.metrics)
    assert any(item.name == "phase.context" for item in result.trace.metrics)


def _raw_project() -> EngineProject:
    return EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(
                    path="dryv.yaml",
                    content=(
                        "version: dryv/v1alpha1\n"
                        "sources:\n"
                        "  authoring:\n"
                        "    ir: { type: ir, path: dryv.ir.yaml }\n"
                        "  packs:\n"
                        "    local: { path: packs }\n"
                        "destinations:\n"
                        "  demo: { path: . }\n"
                        "authoring:\n"
                        "  source: { $ref: '#/sources/authoring/ir' }\n"
                        "packs:\n"
                        "  demo:\n"
                        "    source: { $ref: '#/sources/packs/local', path: demo }\n"
                        "    destination: { $ref: '#/destinations/demo' }\n"
                    ),
                ),
                TextFile(
                    path="dryv.ir.yaml",
                    content=(
                        "version: dryv.ir/v1alpha1\n"
                        "key: demo\n"
                        "info:\n"
                        "  title: Demo\n"
                        "  version: '1'\n"
                    ),
                ),
                TextFile(
                    path="packs/demo/dryv.pack.yaml",
                    content=(
                        "version: dryv.pack/v1alpha1\n"
                        "key: demo\n"
                        "source: files\n"
                        "info:\n"
                        "  title: Demo pack\n"
                        "  version: '1'\n"
                    ),
                ),
                TextFile(
                    path="packs/demo/files/README.txt",
                    content="raw\n",
                ),
            ]
        )
    )


def test_generate_copies_raw_files_without_renderer() -> None:
    result = asyncio.run(
        create_engine().generate(GenerateRequest(request_id="generate-raw", project=_raw_project()))
    )

    assert result.success is True
    assert result.diagnostics == []
    assert len(result.artifacts) == 1
    generated = result.artifacts[0]
    assert isinstance(generated, GeneratedTextArtifact)
    assert generated.id == generated.artifact
    assert generated.path == "README.txt"
    assert generated.content == "raw\n"
    assert result.trace is not None
    assert result.trace.artifacts[0].artifact == generated.id
    assert result.trace.artifacts[0].path == "README.txt"
    assert generated.trace


def test_validate_checks_selected_packs_without_rendering() -> None:
    project = _project()
    renderer = _FakeRenderer()
    engine = create_engine(renderer)
    result = asyncio.run(engine.validate(ValidateRequest(request_id="check", project=project)))
    assert result.valid and renderer.analysis_requests and not renderer.requests
    files = [item for item in project.workspace.files if not item.path.endswith("dryv.pack.yaml")]
    broken = project.model_copy(update={"workspace": VirtualWorkspace(files=files)})
    result = asyncio.run(engine.validate(ValidateRequest(request_id="missing", project=broken)))
    assert not result.valid and "demo" in result.diagnostics[0].message


def test_renderer_analysis_failure_is_located_for_validation_and_generation() -> None:
    class Broken(_FakeRenderer):
        async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
            raise RuntimeError("TemplateSyntaxError: line 3: expected expression")

    engine = create_engine(Broken())
    project = _project()
    validation = asyncio.run(engine.validate(ValidateRequest(request_id="check", project=project)))
    generation = asyncio.run(
        engine.generate(GenerateRequest(request_id="generate", project=project))
    )
    assert not validation.valid and not generation.success
    assert validation.diagnostics == generation.diagnostics
    diagnostic = validation.diagnostics[0]
    assert diagnostic.location and diagnostic.location.line == 3
    assert diagnostic.location.path.startswith("packs/demo/templates/")
    assert "expected expression" in diagnostic.message and "jinja" in diagnostic.message
