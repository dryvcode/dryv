"""Import choices preserve declarations, origins, and canonical meaning."""

from enum import Enum
from http import HTTPStatus
from importlib import import_module
from pathlib import Path
from types import ModuleType

import dryv.author as current
import pytest
from dryv.compiler.mapping import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from authoring_preview import dryv
from authoring_preview.app import App
from authoring_preview.group import Group
from authoring_preview.http import Http, body, respond, status
from authoring_preview.http.status import OK
from authoring_preview.operation import Operation, participation
from authoring_preview.operation import helpers as oh
from authoring_preview.operation.participation import PARTICIPANT
from authoring_preview.property import Property
from authoring_preview.query import filter
from authoring_preview.query.filter import CONTAINS
from authoring_preview.schema import Field, Schema, role
from authoring_preview.schema import helpers as sh
from authoring_preview.schema.role import ENTITY
from authoring_preview.storage import Storage
from authoring_preview.store import Store, Stores
from authoring_preview.transaction import isolation
from authoring_preview.transaction.isolation import SERIALIZABLE


def test_imports_are_same_classes_and_helpers_are_narrow_modules() -> None:
    assert Schema is dryv.Schema
    assert Field is dryv.Field
    assert Operation is dryv.Operation
    assert Property is dryv.Property
    assert Store is dryv.Store
    assert Stores is dryv.Stores
    assert Storage is dryv.Storage
    assert App is dryv.App
    assert Group is dryv.Group
    assert Http is dryv.Http
    assert sh.Facets is dryv.SchemaFacets
    assert oh.Facets is dryv.OperationFacets
    assert sh.Role is dryv.SchemaRole
    assert sh.StringFilter is dryv.StringFilter
    assert sh.Relation is dryv.Relation
    assert sh.relation is dryv.relation
    assert sh.project_field is dryv.project_field
    assert oh.__all__ == ["Facets"]
    for module in (sh, oh):
        assert isinstance(module, ModuleType)
        assert "Facets" in module.__all__
        assert not hasattr(module, "Field")
        assert not hasattr(module, "Operation")


def test_app_constructor_remains_recognized_by_real_sdk_capture() -> None:
    app = App("direct")
    assert isinstance(app, App)
    assert isinstance(app, current.AppDeclaration)
    first = app.snapshot()
    second = app.snapshot()
    assert semantic_ir_digest(compile_ir(first)) == semantic_ir_digest(compile_ir(second))
    assert first.root_applications[0].origin is not None
    assert Path(first.root_applications[0].origin.path).resolve() == Path(__file__).resolve()


def test_facade_and_domain_imports_have_identical_canonical_meaning() -> None:
    def declare(*, direct: bool) -> str:
        domain = Group("choice") if direct else dryv.group("choice")
        text = domain.property("Text", Property.string() if direct else dryv.property.string())

        @domain.schema("Message")
        class Message(Schema):
            value = Field(text) if direct else dryv.field(text)

        endpoint = (
            Operation(input=Message, output=Message)
            if direct
            else dryv.operation(input=Message, output=Message)
        )
        domain.feature("Endpoint").operation("Echo", endpoint)
        if direct:
            endpoint.facets(
                oh.Facets(
                    http=Http.post("/echo")
                    .input(endpoint.input, body())
                    .output(endpoint.output, respond(Http.Status.OK))
                )
            )
        else:
            endpoint.facets(
                dryv.OperationFacets(
                    http=dryv.http.post("/echo")
                    .input(endpoint.input, dryv.body())
                    .output(endpoint.output, dryv.respond(200))
                )
            )
        app = App("choice") if direct else dryv.app("choice")
        return semantic_ir_digest(compile_ir(app.groups(domain).provides(endpoint).snapshot()))

    assert declare(direct=True) == declare(direct=False)


def test_public_import_surface_is_covered_by_design_review() -> None:
    root = Path(__file__).resolve().parents[5]
    decision = root / "docs/reference/decisions/0021-python-authoring-design.md"
    review = (
        decision.read_text().split("## Domain import review matrix\n", 1)[1].split("\n## ", 1)[0]
    )
    modules = (
        "schema",
        "schema.helpers",
        "schema.role",
        "operation",
        "operation.helpers",
        "operation.participation",
        "group",
        "group.helpers",
        "app",
        "storage",
        "store",
        "http",
        "property",
        "context",
        "read",
        "transaction",
        "transaction.isolation",
        "query",
        "query.filter",
        "http.status",
        "schema.purpose",
        "operation.role",
        "mutation",
        "partition",
        "event",
        "websocket",
        "rpc",
        "schedule",
        "workflow",
        "theme",
        "type",
        "interaction",
    )
    for name in modules:
        module = import_module(f"authoring_preview.{name}")
        for symbol in module.__all__:
            if name == "http.status":
                assert "`http.status.*`" in review
            else:
                assert f"`{name}.{symbol}`" in review, f"Unreviewed export: {name}.{symbol}"


@pytest.mark.parametrize(
    ("module", "enum"),
    [
        (role, dryv.SchemaRole),
        (filter, dryv.StringFilter),
        (participation, dryv.Participation),
        (isolation, dryv.Isolation),
        (status, HTTPStatus),
    ],
)
def test_enum_modules_export_original_typed_members(module: ModuleType, enum: type[Enum]) -> None:
    exported = {getattr(module, name) for name in module.__all__}
    assert exported == set(enum)
    for name in module.__all__:
        assert getattr(module, name) is enum[name]


def test_direct_constants_and_namespace_constants_are_identical() -> None:
    assert ENTITY is role.ENTITY is dryv.SchemaRole.ENTITY
    assert CONTAINS is filter.CONTAINS is dryv.StringFilter.CONTAINS
    assert PARTICIPANT is participation.PARTICIPANT is dryv.Participation.PARTICIPANT
    assert SERIALIZABLE is isolation.SERIALIZABLE is dryv.Isolation.SERIALIZABLE
    assert OK is status.OK is Http.Status.OK
    assert respond(OK) == dryv.respond(200)


def test_field_project_preserves_source_and_nullability_without_mutating_descriptors() -> None:
    from collaboration.models import Task

    selected = Field.project(Task.parent_id)
    assert selected.source is Task.parent_id
    assert selected.owner is None
    assert selected.spec is not Task.parent_id.spec
    assert selected.spec.to_state().nullable
    assert Task.parent_id.source is None
    assert selected.optional().usage.optional is True
    assert selected.usage.optional is None


def test_field_project_matches_existing_facade_projection_meaning() -> None:
    def declare(*, method: bool) -> str:
        group = Group("projectionchoice")
        text = group.property("Text", Property.string())

        @group.schema("Source")
        class Source(Schema):
            title = Field(text).nullable()

        @group.projection("Summary", source=Source, purpose=dryv.ProjectionPurpose.READ)
        class Summary(Schema):
            label = Field.project(Source.title) if method else dryv.project_field(Source.title)

        assert Summary.label.owner is Summary
        return semantic_ir_digest(compile_ir(App("choice").groups(group).snapshot()))

    assert declare(method=True) == declare(method=False)


def test_completion_import_choices_are_the_same_contracts() -> None:
    from authoring_preview.interaction import Collect, Invoke, Present, Surface, View
    from authoring_preview.query import Parameter, Parameters
    from authoring_preview.read import Read
    from authoring_preview.theme import Color, Theme, Token, Tokens
    from authoring_preview.type import Type
    from authoring_preview.workflow import Call, Workflow

    assert Read is dryv.Read is dryv.read
    assert Parameter is dryv.Parameter
    assert Parameters is dryv.Parameters
    assert Workflow is dryv.Workflow and Call is dryv.Call
    assert Theme is dryv.Theme and Token is dryv.Token and Tokens is dryv.Tokens
    assert Color is dryv.Color and Type is dryv.Type
    assert Collect is dryv.Collect and Invoke is dryv.Invoke and Present is dryv.Present
    assert Surface is dryv.Surface and View is dryv.View
