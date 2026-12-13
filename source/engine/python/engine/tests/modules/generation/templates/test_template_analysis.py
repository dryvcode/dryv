from __future__ import annotations

import asyncio

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.packs import PackInputDeclaration
from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
    RendererProvider,
    TemplateAnalysisRequest,
    TemplateAnalysisResult,
    TemplateResource,
    TemplateSnapshot,
)
from dryv.engine.modules.generation.templates.analysis import AnalysisCache
from dryv.engine.modules.generation.templates.paths import (
    ContextRequestError,
    DeclaredInput,
    InvocationEnvelope,
    parse_path,
    validate_path,
)


def snapshot(content: str = "hello") -> TemplateSnapshot:
    return TemplateSnapshot(
        provider=RendererProvider(name="jinja", version="0.0.0"),
        root="demo.j2",
        resources=(TemplateResource.create("demo.j2", content),),
    )


@pytest.mark.parametrize(
    "path",
    [
        "schema.fields[].name.camel",
        "schema.fields[].value.property.primitive.constraints.scale",
        "schema.fields[].value.schema.fields[].name.local",
        "schema.extends.name.pascal",
        "file.dependencies[].target.id",
        "file.exports[].path.relative",
        "application.name.raw",
    ],
)
def test_paths_use_registry(path: str) -> None:
    parsed = parse_path(path)
    result = validate_path(parsed, InvocationEnvelope(subject="schema", scope="each"))
    assert result.path.canonical == path


@pytest.mark.parametrize(
    "path",
    [
        "operations[].input.fields[].array.has_min",
        "operations[].input.fields[].nullable",
    ],
)
def test_operation_input_field_paths_use_schema_field_contract(path: str) -> None:
    parsed = parse_path(path)
    result = validate_path(parsed, InvocationEnvelope(subject="operation", scope="all"))
    assert result.path.canonical == path


def test_object_type_item_registration_is_traversable() -> None:
    validate_path(
        parse_path("property.record.values.fields[].type.kind"),
        InvocationEnvelope(subject="property.record", scope="each"),
    )


@pytest.mark.parametrize(
    "path",
    [
        "schema.fields.name",
        "schema.name[].camel",
        "schema.name.raw.bad",
        "schema.bad",
        "field.name",
        "schema..name",
        "schema.fields[*]",
        "pack.inputs.secret",
    ],
)
def test_rejects_invalid_requests(path: str) -> None:
    with pytest.raises(ContextRequestError):
        validate_path(parse_path(path), InvocationEnvelope(subject="schema", scope="each"))


def test_envelope_is_not_inferred_from_cardinality() -> None:
    envelope = InvocationEnvelope(subject="schema", scope="all")
    validate_path(parse_path("schemas[].name.pascal"), envelope)
    with pytest.raises(ContextRequestError, match="unavailable"):
        validate_path(parse_path("schema.name.pascal"), envelope)
    with pytest.raises(ContextRequestError, match="unavailable"):
        validate_path(parse_path("feature.name.raw"), envelope)


def test_declared_maps_and_subtree_boundaries() -> None:
    envelope = InvocationEnvelope(
        inputs=(DeclaredInput("package_name", PackInputDeclaration(type="string")),),
        symbol_keys=("model",),
    )
    validate_path(parse_path("pack.inputs.package_name"), envelope)
    validate_path(parse_path("file.symbols.model"), envelope)
    for path in ("pack.inputs", "file.symbols"):
        with pytest.raises(ContextRequestError, match="explicit declared key"):
            validate_path(parse_path(path), envelope)
    # A scalar has no children, so a subtree request for it is an exact request.
    assert validate_path(parse_path("file.symbol"), envelope, subtree=True).subtree is False


def test_list_inputs_with_defaults_and_allowed_values_are_usable() -> None:
    declaration = PackInputDeclaration(type="string[]", default=[], allowed=[[], ["a"]])
    envelope = InvocationEnvelope(inputs=(DeclaredInput("operations", declaration),))

    result = validate_path(parse_path("pack.inputs.operations"), envelope)

    assert result.path.canonical == "pack.inputs.operations"


def test_snapshot_rejects_mutation_and_changed_digest() -> None:
    original = snapshot()
    assert original.identity != snapshot("changed").identity
    with pytest.raises(ValidationError):
        TemplateResource(source="../secret", content="x", digest="bad")
    with pytest.raises(ValidationError):
        original.__setattr__("root", "other.j2")
    assert TemplateSnapshot.model_validate_json(original.model_dump_json()) == original


def test_requirement_order_is_canonical() -> None:
    with pytest.raises(ValidationError):
        ContextRequirementSet(
            exact=(ExactContextRequirement(path="z"), ExactContextRequirement(path="a"))
        )


class Analyzer:
    calls = 0

    async def analyze(self, request: TemplateAnalysisRequest) -> TemplateAnalysisResult:
        self.calls += 1
        return TemplateAnalysisResult(
            identity=request.snapshot.identity, requirements=ContextRequirementSet()
        )


def test_cache_reuses_analysis_but_invalidates_snapshot_changes() -> None:
    async def exercise() -> None:
        cache = AnalysisCache(limit=1)
        analyzer = Analyzer()
        await cache.analyze(snapshot(), analyzer)
        await cache.analyze(snapshot(), analyzer)
        assert analyzer.calls == 1
        await cache.analyze(snapshot("changed"), analyzer)
        await cache.analyze(snapshot(), analyzer)
        assert analyzer.calls == 3

    asyncio.run(exercise())


def test_template_protocol_is_v1alpha1_only() -> None:
    current = snapshot()
    assert current.version == "dryv.templates/v1alpha1"

    result = TemplateAnalysisResult(
        identity=current.identity,
        requirements=ContextRequirementSet(),
    )
    assert result.version == "dryv.templates/v1alpha1"

    rejected = current.model_dump_json().replace(
        "dryv.templates/v1alpha1",
        "dryv.templates/v1alpha2",
        1,
    )
    with pytest.raises(ValidationError):
        TemplateSnapshot.model_validate_json(rejected)


@pytest.mark.parametrize(
    ("path", "scope"), [("views[].parts[].kind", "all"), ("view.parts[].kind", "each")]
)
def test_available_view_root_is_not_shadowed_by_unavailable_view_part_root(
    path: str, scope: str
) -> None:
    from typing import cast

    from dryv.engine.contracts.generation.packs import SelectionScope

    result = validate_path(
        parse_path(path), InvocationEnvelope(subject="view", scope=cast(SelectionScope, scope))
    )
    assert result.root_type.key == "view"


def test_view_part_root_is_still_available_for_view_part_selection() -> None:
    result = validate_path(
        parse_path("views.parts[].kind"), InvocationEnvelope(subject="view.part", scope="all")
    )
    assert result.root_type.key == "view-part"
