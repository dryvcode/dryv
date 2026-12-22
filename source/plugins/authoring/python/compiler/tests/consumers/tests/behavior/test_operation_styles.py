"""Every declaration style describes one action, independently of HTTP scope placement."""

import pytest
from dryv.author import HttpScope, dryv
from dryv.author.event import BEST
from dryv.author.http import Http, RestOf
from dryv.author.http.io import JSON, PROBLEM, XML, Req, Res
from dryv.author.operation import Operation
from dryv.author.rpc import Rpc
from dryv.compiler.modules.lowering.compile import compile_app
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation.common.scopes import _effective_scope_http_path


def _rename(style: str, location: str = "group") -> DryvIR:
    group = dryv.Group("projects")
    projects = group.feature("Projects")
    text = group.property("Name", dryv.Property.string())

    class Membership(dryv.Context):
        organization_id = dryv.slot(text)

    member = group.policy("Member", requires=Membership, custom=True)
    missing = group.failure("NotFound")
    conflict = group.failure("VersionConflict")

    @group.schema
    class OrgPath(dryv.Schema):
        organization_id = dryv.Field(text)

    @group.schema
    class Edit(dryv.Schema):
        id = dryv.Field(text)
        name = dryv.Field(text)

    @group.schema
    class View(dryv.Schema):
        name = dryv.Field(text)

    changed = projects.event("Renamed", payload=View, delivery=BEST)
    api = dryv.App("api").groups(group)
    root = HttpScope(
        "/v1", req=JSON, res=XML, errors=PROBLEM, statuses={missing: 404, conflict: 409}
    )
    orgs = root.scope("/organizations/{organization_id}", path=OrgPath, confirms=member)
    scope = orgs.scope("/projects")
    if location == "group":
        group.scope.http(scope)
    elif location == "feature":
        projects.scope.http(scope)
    elif location == "all":
        api.scope.http(root)
        group.scope.http(orgs)
        projects.scope.http(scope)
    route = Http.patch(
        "/{id}",
        Req(body=RestOf(Edit)),
        Res(200, View),
        scope=scope if location in {"all", "route"} else None,
    )
    rpc = Rpc("projects.rename")
    if style == "class":

        @projects.operation
        class Rename(Operation):
            input = (OrgPath, Edit)
            output = View
            requires = member
            failures = (missing, conflict)
            emits = changed
            facets = (route, rpc)

        api.provides(Rename)
    elif style == "keywords":
        api.provides(
            projects.operation(
                "Rename",
                input=[OrgPath, Edit],
                output=View,
                requires=member,
                failures=(missing, conflict),
                emits=changed,
                facets=(route, rpc),
            )
        )
    elif style == "fluent":
        api.provides(
            projects.operation("Rename")
            .requires(member)
            .input(OrgPath, Edit)
            .output(View)
            .fails(missing, conflict)
            .emits(changed)
            .facets(route, rpc)
        )
    else:
        api.provides(
            projects.operation("Rename", input=[OrgPath, Edit], output=View)
            .requires(member)
            .fails(missing, conflict)
            .emits(changed)
            .facets(route, rpc)
        )
    if location == "app":
        api.scope.http(scope)
    project = dryv.Project("example").apps(api)
    first = compile_app(project)
    assert first == compile_app(project)
    return first


def test_four_styles_produce_the_same_validated_contract() -> None:
    assert (
        len(
            {
                semantic_ir_digest(_rename(style))
                for style in ("keywords", "fluent", "class", "mixed")
            }
        )
        == 1
    )


@pytest.mark.parametrize("location", ["group", "feature", "app", "route", "all"])
def test_each_scope_contributes_its_prefix_and_settings_once(location: str) -> None:
    ir = _rename("class", location)
    op = ir.operations["projects.Rename"]
    http = op.facets.http
    assert http is not None
    assert (
        _effective_scope_http_path(ir, "api", "projects", http.path)
        == "/v1/organizations/{organization_id}/projects/{id}"
    )
    assert [b.port.field for b in http.inputs if getattr(b.source, "confirmed_by", None)] == [
        "organization_id"
    ]
    assert http.outputs[0].response.representations[0].kind == "xml"
    assert sorted((f.status, f.representation.kind) for f in http.failures) == [
        (404, "problem"),
        (409, "problem"),
    ]
    assert ir.failures["projects.VersionConflict"].code == "VERSION_CONFLICT"
    assert ir.events["projects.Renamed"].delivery == BEST
    assert op.facets.rpc is not None and op.facets.rpc.method == "projects.rename"


def test_a_mixed_declaration_cannot_replace_the_input_or_facets() -> None:
    group = dryv.Group("mixed")
    text = group.property("Name", dryv.Property.string())

    @group.schema
    class Edit(dryv.Schema):
        name = dryv.Field(text)

    action = group.operation("Edit", input=Edit, facets=Rpc("items.edit"))
    with pytest.raises(dryv.AuthoringError, match="input is already set"):
        action.input(Edit)
    with pytest.raises(dryv.AuthoringError, match="facets is already set"):
        action.facets(Rpc("items.replace"))
