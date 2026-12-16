"""Import choices preserve declarations, origins, and canonical meaning."""

from enum import Enum
from http import HTTPStatus
from importlib import import_module
from pathlib import Path
from types import ModuleType

import pytest
from dryv.author import dryv
from dryv.author.app import App
from dryv.author.group import Group
from dryv.author.http import Http, body, respond, status
from dryv.author.http.status import OK
from dryv.author.modules.composition.composition import AppDeclaration as native_AppDeclaration
from dryv.author.operation import OperationValue as Operation
from dryv.author.operation import helpers as oh
from dryv.author.operation import participation
from dryv.author.operation.participation import PARTICIPANT
from dryv.author.policy import role as policy_role
from dryv.author.property import Property
from dryv.author.query import filter
from dryv.author.query.filter import CONTAINS
from dryv.author.schema import Field, Schema, role
from dryv.author.schema import helpers as sh
from dryv.author.schema.role import ENTITY
from dryv.author.storage import Storage
from dryv.author.store import Store, Stores
from dryv.author.transaction import isolation
from dryv.author.transaction.isolation import SERIALIZABLE
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest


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
    assert isinstance(app, native_AppDeclaration)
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
    root = next(
        parent for parent in Path(__file__).resolve().parents if (parent / "source/engine").is_dir()
    )
    decision = root / "docs/contributing/development/python-authoring-review.md"
    review = (
        decision.read_text().split("## Domain import review matrix\n", 1)[1].split("\n## ", 1)[0]
    )
    package = Path(dryv.__file__).resolve().parent
    modules = {
        ".".join(source.relative_to(package).with_suffix("").parts).removesuffix(".__init__")
        for source in package.rglob("*.py")
        if source.relative_to(package).parts[0] not in {"contracts", "modules"}
        and not any(
            part.startswith("_") and part != "__init__.py"
            for part in source.relative_to(package).parts
        )
    } - {"__init__", "dryv"}
    for name in modules:
        module = import_module(f"dryv.author.{name}")
        for symbol in module.__all__:
            if name in {"http.status", "schema.geometry"}:
                assert f"`{name}.*`" in review
            else:
                assert f"`{name}.{symbol}`" in review, f"Unreviewed export: {name}.{symbol}"


@pytest.mark.parametrize(
    ("module", "enum"),
    [
        (role, dryv.SchemaRole),
        (policy_role, dryv.PolicyRole),
        (filter, dryv.Filter),
        (participation, dryv.Participation),
        (isolation, dryv.Isolation),
        (status, HTTPStatus),
    ],
)
def test_enum_modules_export_original_typed_members(module: ModuleType, enum: type[Enum]) -> None:
    exported = {getattr(module, name) for name in module.__all__}
    expected = set(enum)
    if module is filter:
        expected.update(dryv.FilterSet)
    assert exported == expected
    for member in expected:
        assert getattr(module, member.name) is member


def test_direct_constants_and_namespace_constants_are_identical() -> None:
    assert ENTITY is role.ENTITY is dryv.SchemaRole.ENTITY
    assert CONTAINS is filter.CONTAINS is dryv.Filter.CONTAINS
    assert PARTICIPANT is participation.PARTICIPANT is dryv.Participation.PARTICIPANT
    assert SERIALIZABLE is isolation.SERIALIZABLE is dryv.Isolation.SERIALIZABLE
    assert OK is status.OK is Http.Status.OK
    assert respond(OK) == dryv.respond(200)


@pytest.mark.parametrize(
    ("name", "original", "code"),
    [
        ("CONTENT_TOO_LARGE", "REQUEST_ENTITY_TOO_LARGE", 413),
        ("URI_TOO_LONG", "REQUEST_URI_TOO_LONG", 414),
        ("RANGE_NOT_SATISFIABLE", "REQUESTED_RANGE_NOT_SATISFIABLE", 416),
        ("UNPROCESSABLE_CONTENT", "UNPROCESSABLE_ENTITY", 422),
    ],
)
def test_standard_http_status_names_preserve_identity(name: str, original: str, code: int) -> None:
    member = getattr(status, name)
    assert name in status.__all__
    assert member is getattr(status, original) is HTTPStatus(code)
    assert respond(member) == dryv.respond(code)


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
    from dryv.author.interaction import Collect, Invoke, Present, Surface, View
    from dryv.author.query import Parameter, Parameters
    from dryv.author.read import Read
    from dryv.author.theme import Color, Theme, Token, Tokens
    from dryv.author.type import Type
    from dryv.author.workflow import Call, Workflow

    assert Read is dryv.Read is dryv.read
    assert Parameter is dryv.Parameter
    assert Parameters is dryv.Parameters
    assert Workflow is dryv.Workflow and Call is dryv.Call
    assert Theme is dryv.Theme and Token is dryv.Token and Tokens is dryv.Tokens
    assert Color is dryv.Color and Type is dryv.Type
    assert Collect is dryv.Collect and Invoke is dryv.Invoke and Present is dryv.Present
    assert Surface is dryv.Surface and View is dryv.View


def test_geometry_namespace_is_closed_and_matches_canonical_vocabulary() -> None:
    from typing import get_args

    from dryv.author.schema import geometry
    from dryv.engine.contracts.semantic.definitions.schemas import GeometryDimensions, GeometryShape

    assert {value.value for value in dryv.GeometryKind} == set(get_args(GeometryShape))
    assert {value.value for value in dryv.GeometryAxes} == set(get_args(GeometryDimensions))
    value_contracts = {
        "GeometryKind",
        "GeometryAxes",
        "GeometryValue",
        "Point",
        "LineString",
        "Polygon",
        "MultiPoint",
        "MultiLineString",
        "MultiPolygon",
        "GeometryCollection",
    }
    members = {*dryv.GeometryKind, *dryv.GeometryAxes}
    assert set(geometry.__all__) == value_contracts | {member.name for member in members}
    for member in members:
        assert getattr(geometry, member.name) is member
