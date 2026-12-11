"""Check public authoring examples independently of compiler or Engine acceptance."""

import ast
import json
import subprocess
from functools import lru_cache
from importlib import import_module, util
from pathlib import Path
from types import ModuleType
from typing import Literal, NotRequired, TypedDict, cast

import pytest
from dryv.author import dryv

ROOT = Path(__file__).resolve().parents[2]
REPO = next(
    parent for parent in Path(__file__).resolve().parents if (parent / "source/engine").is_dir()
)


class Capability(TypedDict):
    id: str
    section: int
    declaration: str
    field: NotRequired[str]
    public_api: str
    example: str
    authoring: Literal["passing", "failing", "not checked"]
    compilation: Literal["passing", "failing", "not checked"]
    diagnostic: str | None
    baseline_entrypoints: list[str]


class Section(TypedDict):
    order: int
    name: str
    review: str


class Restriction(TypedDict):
    id: str
    scope: str
    example: str
    reproducer: str
    diagnostic: str
    existing_contract: str
    proposal: str


class Checklist(TypedDict):
    scope: str
    baseline: str
    sections: list[Section]
    capabilities: list[Capability]
    limitations: list[Restriction]


def checklist() -> Checklist:
    return cast(Checklist, json.loads((ROOT / "authoring_checklist.json").read_text()))


@lru_cache
def example_module(example: str) -> ModuleType:
    if example.startswith("../"):
        path = (ROOT / example).resolve()
        assert path.is_relative_to(REPO)
        spec = util.spec_from_file_location("authoring_checklist_" + path.stem, path)
        assert spec is not None and spec.loader is not None
        module = util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return import_module(example.removesuffix(".py").replace("/", "."))


@lru_cache
def author_names(example: str) -> frozenset[str]:
    path = ROOT / example
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            assert ".modules" not in node.module, f"Internal import in {example}"
            assert ".contracts" not in node.module, f"Serialized contract import in {example}"
            assert not node.module.startswith(("dryv.compiler", "dryv.engine"))
    module = example_module(example)
    app = getattr(module, "project", None) or module.app
    assert isinstance(app, (dryv.App, dryv.Project))
    first = frozenset(item.name for item in app.snapshot().declarations)
    assert first == frozenset(item.name for item in app.snapshot().declarations)
    return first


@lru_cache
def author_fields(example: str, declaration: str) -> frozenset[str]:
    from dryv.author.contracts import SchemaState

    module = example_module(example)
    app = module.app
    assert isinstance(app, dryv.App)
    state = next(item.state for item in app.snapshot().declarations if item.name == declaration)
    assert isinstance(state, SchemaState)
    return frozenset(state.fields)


@pytest.mark.parametrize("capability", checklist()["capabilities"], ids=lambda row: row["id"])
def test_public_declaration_can_be_authored(capability: Capability) -> None:
    assert capability["declaration"] in author_names(capability["example"])
    if "field" in capability:
        assert capability["field"] in author_fields(
            capability["example"], capability["declaration"]
        )


def test_checklist_sections_have_explicit_order_and_distinct_entries() -> None:
    data = checklist()
    assert [section["order"] for section in data["sections"]] == list(range(1, 13))
    assert len({row["id"] for row in data["capabilities"]}) == len(data["capabilities"])
    for row in data["capabilities"]:
        assert row["public_api"]
        assert 1 <= row["section"] <= 12
        if row["authoring"] == "failing" or row["compilation"] == "failing":
            assert row["diagnostic"], row["id"]


def test_property_factory_baseline_is_mapped_without_counting_aliases_as_missing() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    expected = {
        name
        for name in baseline
        if name.startswith(("python:prop", "typescript:property.")) or name == "typescript:property"
    }
    mapped = {
        name
        for row in checklist()["capabilities"]
        for name in row["baseline_entrypoints"]
        if name.startswith(("python:prop", "typescript:property"))
    }
    assert mapped == expected


def test_every_supported_string_format_has_a_public_example() -> None:
    from typing import get_args

    from dryv.author.contracts import StringFormat, StringPropertyState

    from capability_examples.propertymatrix import app

    formats = {
        item.state.format
        for item in app.snapshot().declarations
        if isinstance(item.state, StringPropertyState) and item.state.format is not None
    }
    assert formats == set(get_args(StringFormat))


def test_field_and_source_baseline_is_mapped_to_public_authoring_examples() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    expected = {
        name
        for name in baseline
        if name
        in {
            "python:field",
            "typescript:FieldSelectState",
            "typescript:FieldQueryState",
            "typescript:FieldPolicyState",
            "typescript:FieldMutationState",
            "typescript:SchemaFieldState",
        }
        or name.startswith(
            (
                "python:source",
                "typescript:source",
                "typescript:SchemaFieldSpec.",
                "python:FieldSpec",
                "typescript:FieldSource",
                "typescript:SourceInput",
            )
        )
    }
    mapped = {
        name
        for row in checklist()["capabilities"]
        for name in row["baseline_entrypoints"]
        if name in expected
    }
    assert mapped == expected


def test_schema_and_projection_baseline_is_mapped_except_storage_view_ownership() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    # Storage views belong to the next storage-facet pass, rather than a schema-body API.
    expected = {
        name
        for name in baseline
        if not name.endswith(".views")
        and (
            name.startswith(
                (
                    "python:SchemaDeclaration",
                    "typescript:SchemaDeclaration",
                    "typescript:ProjectionDeclaration",
                )
            )
            or name
            in {
                "python:schema",
                "python:schema_from_query",
                "python:projection",
                "typescript:schema",
                "typescript:schema.fromQuery",
                "typescript:schema.fromQuerySelection",
                "typescript:projection",
                "typescript:SchemaRoleState",
                "typescript:ProjectionPurposeState",
            }
        )
    }
    mapped = {
        name
        for row in checklist()["capabilities"]
        for name in row["baseline_entrypoints"]
        if name in expected
    }
    assert mapped == expected


def test_storage_baseline_entrypoints_have_public_capability_examples() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    support = {
        "python:storage",
        "python:store",
        "python:change_binding",
        "python:partition",
        "python:partitioning",
        "python:partition_series",
        "python:default_bound",
        "python:list_bound",
        "python:range_bound",
        "python:hash_bound",
        "python:SchemaDeclaration.views",
        "typescript:SchemaDeclaration.views",
        "typescript:ChangeBindingState",
        "typescript:PartitionBoundState",
        "typescript:PartitionScalarState",
        "typescript:RangePartitionSeriesState",
        "typescript:SchemaStorageFacetState",
        "typescript:StoragePartitionState",
        "typescript:StoragePartitioningState",
        "typescript:StoreReferenceState",
        "typescript:StoreState",
    }
    expected = {
        name for name in baseline if name.startswith("typescript:StorageFacet") or name in support
    }
    mapped = {
        name
        for row in checklist()["capabilities"]
        if row["section"] == 4
        for name in row["baseline_entrypoints"]
    }
    assert expected <= mapped


def test_expression_and_policy_baseline_has_public_examples() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    expected = {
        name
        for name in baseline
        if name == "python:expression"
        or name == "python:policy"
        or name.startswith(
            (
                "python:expression.",
                "typescript:expression.",
                "typescript:PolicyDeclaration",
                "python:ExpressionDeclaration",
                "typescript:ExpressionDeclaration",
            )
        )
        or name
        in {
            "typescript:ExpressionInput",
            "typescript:ExpressionState",
            "typescript:ExpressionValueState",
            "typescript:PolicyState",
        }
    }
    mapped = {
        name
        for row in checklist()["capabilities"]
        if row["section"] == 5
        for name in row["baseline_entrypoints"]
    }
    assert expected <= mapped


def test_operation_contract_baseline_maps_examples_or_explicit_owning_sections() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    # Read/mutation execution belongs to section 7; transport attachment belongs to section 11.
    deferred = {
        "python:OperationDeclaration.query",
        "typescript:OperationDeclaration.query",
        "typescript:OperationDeclaration.queryFromInput",
        "python:OperationDeclaration.mutation",
        "typescript:OperationDeclaration.mutation",
        "python:OperationDeclaration.facets",
        "typescript:OperationDeclaration.facets",
    }
    expected = {
        name
        for name in baseline
        if name.startswith(
            (
                "python:OperationDeclaration",
                "typescript:OperationDeclaration",
                "python:FailureDeclaration",
                "typescript:FailureDeclaration",
            )
        )
    } - deferred
    mapped = {
        name
        for row in checklist()["capabilities"]
        if row["section"] == 6
        for name in row["baseline_entrypoints"]
        if name in expected
    }
    assert mapped == expected


def test_read_and_mutation_declaration_baseline_is_mapped() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    expected = {
        name
        for name in baseline
        if name.startswith(
            (
                "typescript:QueryDeclaration",
                "typescript:QueryColumn",
                "python:MutationDeclaration",
                "typescript:MutationDeclaration",
                "python:mutation",
                "typescript:mutation",
            )
        )
    }
    mapped = {
        name
        for row in checklist()["capabilities"]
        if row["section"] == 7
        for name in row["baseline_entrypoints"]
        if name in expected
    }
    assert mapped == expected


def test_transaction_baseline_and_restrictions_are_explicit() -> None:
    data = checklist()
    baseline = cast(dict[str, object], json.loads((ROOT / data["baseline"]).read_text()))
    expected = {
        name
        for name in baseline
        if name.startswith(
            (
                "python:Transaction",
                "typescript:Transaction",
                "python:transaction_query",
                "typescript:transactionQuery",
            )
        )
    }
    mapped = {
        name
        for row in data["capabilities"]
        if row["section"] == 8
        for name in row["baseline_entrypoints"]
    }
    assert expected <= mapped
    for restriction in data["limitations"]:
        assert (ROOT / restriction["example"]).is_file()
        assert all(restriction.values())


def test_composition_baseline_is_mapped_with_interface_and_interaction_ownership_explicit() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    prefixes = tuple(
        language + kind
        for language in ("python:", "typescript:")
        for kind in (
            "AppDeclaration",
            "ApplicationDeclaration",
            "GroupDeclaration",
            "FeatureDeclaration",
            "ProjectDeclaration",
        )
    )
    related = {
        "typescript:ApplicationOptions",
        "typescript:ApplicationRef",
        "typescript:ApplicationState",
        "typescript:FeatureOwnedRegistry",
        "typescript:FeatureRef",
        "typescript:FeatureState",
        "typescript:GroupOptions",
        "typescript:GroupRef",
        "typescript:GroupState",
        "python:application",
        "typescript:application",
        "python:feature",
        "typescript:feature",
        "typescript:group",
    }
    expected = {name for name in baseline if name.startswith(prefixes) or name in related}
    mapped = {name for row in checklist()["capabilities"] for name in row["baseline_entrypoints"]}
    assert not expected - mapped


def test_composition_matrix_preserves_ownership_and_explicit_wiring() -> None:
    from capability_examples.compositionmatrix import project

    snapshot = project.snapshot()
    assert snapshot == project.snapshot()
    feature_owned = {
        item.kind
        for item in snapshot.declarations
        if getattr(item.state, "feature", None) is not None
    }
    assert {item.name for item in snapshot.declarations} >= {
        "Records",
        "Record",
        "Lookup",
        "Identity",
        "Refresh",
    }
    applications = {item.name: item.state for item in snapshot.root_applications}
    assert set(applications) == {"composition_api", "composition_web"}
    assert len(applications["composition_api"].provides) == 2
    assert len(applications["composition_web"].consumes) == 2
    assert applications["composition_api"].stores[0].write
    assert not applications["composition_web"].stores
    assert len(applications["composition_api"].policies) == 1
    assert not applications["composition_web"].policies
    assert applications["composition_api"].execution is not None
    assert applications["composition_web"].execution is None
    assert snapshot.info.title == "Composition contracts"
    assert feature_owned == {
        "primitive",
        "schema",
        "query",
        "expression",
        "policy",
        "failure",
        "event",
        "operation",
        "view",
        "workflow",
    }


def test_events_and_workflows_have_finite_baseline_evidence() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    prefixes = (
        "Event",
        "Workflow",
        "Compensation",
        "StepCompensation",
        "JoinStep",
        "ForkStep",
        "WaitStep",
        "NestedWorkflowStep",
        "OperationStep",
    )
    functions = {
        "event",
        "workflow",
        "fork_step",
        "join_step",
        "wait_for",
        "operation_step",
        "workflow_step",
        "forkStep",
        "joinStep",
        "waitFor",
        "operationStep",
        "workflowStep",
        "event_input",
        "event_output",
        "event_policy",
        "event_object",
        "event_literal",
        "eventInput",
        "eventOutput",
        "eventPolicy",
        "eventObject",
        "eventLiteral",
    }
    expected = {
        name
        for name in baseline
        if name.split(":", 1)[1].startswith(prefixes) or name.split(":", 1)[1] in functions
    }
    mapped = {name for row in checklist()["capabilities"] for name in row["baseline_entrypoints"]}
    assert not expected - mapped


def test_interface_matrix_covers_explicit_mappings_without_implementation_or_access() -> None:
    from dryv.author.contracts import OperationState

    from capability_examples.interfacematrix import app

    snapshot = app.snapshot()
    states = {
        item.name: item.state
        for item in snapshot.declarations
        if isinstance(item.state, OperationState)
    }
    assert states["Echo"].facets.http is not None
    assert states["Echo"].facets.http.description
    methods = {
        state.facets.http.method for state in states.values() if state.facets.http is not None
    }
    assert methods == {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"}
    assert not states["Head"].inputs and not states["Head"].outputs
    application = snapshot.root_applications[0].state
    assert not application.stores and not application.provides and not application.policies
    assert app.snapshot() == snapshot


def test_interaction_matrix_includes_every_token_kind_and_keeps_metadata() -> None:
    from typing import get_args, get_type_hints

    from dryv.author.contracts import ThemeState, ThemeTokenState, ViewState

    from capability_examples.interactionmatrix import app

    snapshot = app.snapshot()
    theme = next(item.state for item in snapshot.declarations if isinstance(item.state, ThemeState))
    assert {token.kind for token in theme.tokens.values()} == set(
        get_args(get_type_hints(ThemeTokenState)["kind"])
    )
    detail = next(item.state for item in snapshot.declarations if item.name == "Detail")
    assert isinstance(detail, ViewState)
    assert detail.tags == ("detail",)
    assert detail.parts["display"].explanations
    assert theme.tags == ("brand",)
    assert set(theme.modes) == {"light", "dark"}
    assert app.snapshot() == snapshot


def test_entire_retained_baseline_has_capability_evidence_without_unknown_names() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    data = checklist()
    mapped = {name for row in data["capabilities"] for name in row["baseline_entrypoints"]}
    assert mapped == set(baseline)
    assert all(row["authoring"] == "passing" for row in data["capabilities"])


def test_retained_pure_type_usage_restriction_has_a_reproducible_diagnostic() -> None:
    completed = subprocess.run(
        ["bun", str(ROOT / "fixtures/type-usage-limitation.ts")],
        cwd=REPO,
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode != 0
    assert (
        "TypeError: value usage modifiers are not valid in a pure type position" in completed.stderr
    )


def test_subprocess_compilation_evidence_covers_current_sources_and_all_capabilities() -> None:
    from verify_compilation import Report, inputs_digest, standalone_examples

    report = cast(Report, json.loads((ROOT / "compilation_results.json").read_text()))
    expected = {row["example"] for row in checklist()["capabilities"]} | standalone_examples()
    assert {row["example"] for row in report["results"]} == expected
    assert len(report["results"]) == len(expected)
    assert report["inputs_sha256"] == inputs_digest(), (
        "Rerun verify_compilation.py after source changes"
    )
    assert all(
        row["status"] == "passing" and row["stage"] == "complete" for row in report["results"]
    )
    assert all(row["document_sha256"] and row["diagnostic"] is None for row in report["results"])
    assert all(row["compilation"] == "passing" for row in checklist()["capabilities"])
    assert all((REPO / row["entrypoint"]).is_file() for row in report["results"])
