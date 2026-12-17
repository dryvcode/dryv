from __future__ import annotations

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_interaction_contexts_are_typed_and_owned_by_one_view() -> None:
    from dryv.author.interaction import Invoke, View

    from capability_examples.interaction import Id

    group = dryv.Group("viewcontext")

    class Arguments(dryv.Input):
        id = dryv.Field(Id)

    class Context(dryv.Context):
        id = dryv.slot(Id)

    endpoint = group.operation("Show", dryv.Operation(input=Arguments))
    first = View(contexts=Context)
    second = View(contexts=Context)
    wrong = Invoke(endpoint).bind(endpoint.input.field(Arguments.id), first.context(Context.id))
    second.part("show", wrong)
    group.view("Second", second)
    with pytest.raises(native_AuthoringError, match="another view"):
        dryv.App("viewcontext").groups(group).snapshot()
    with pytest.raises(native_AuthoringError, match="reused"):
        first.part("reuse", wrong)


def test_interface_descriptions_and_failure_representations_match_typescript(
    tmp_path: Path,
) -> None:
    domain = dryv.Group("facetmetadata")
    unavailable = domain.failure("Unavailable", "SERVICE_UNAVAILABLE")
    endpoint = domain.feature("Endpoints").operation("Run", dryv.Operation().failures(unavailable))
    http = (
        dryv.Http.post("/run")
        .description("Run the task")
        .failure(
            unavailable,
            status=503,
            representation=dryv.xml(),
        )
    )
    websocket = dryv.WebSocket("/run").description("Task messages")
    rpc = dryv.Rpc("run").description("Run over RPC")
    schedule = dryv.Schedule(dryv.Interval(60)).description("Every minute")
    endpoint.facets(
        dryv.OperationFacets(http=http, websocket=websocket, rpc=rpc, schedule=schedule)
    )
    actual = compile_ir(dryv.App("facetmetadata").groups(domain).provides(endpoint).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "facetmetadata")
    )
    for facet in (http, websocket, rpc, schedule):
        with pytest.raises(dryv.AuthoringError, match="attached"):
            facet.description("Too late")
    with pytest.raises(dryv.AuthoringError, match="different operation"):
        dryv.Operation().facets(dryv.OperationFacets(schedule=schedule))


def test_a_facet_carries_tags_roles_and_notes() -> None:
    domain = dryv.Group("facettags")
    endpoint = domain.feature("Endpoints").operation("Run", dryv.Operation())
    http = (
        dryv.Http.post("/run")
        .tags("public")
        .roles("action", "costly")
        .notes(dryv.Note.Kind.ADVICE, "Retry with backoff")
    )
    rpc = dryv.Rpc("run").tags("internal")
    endpoint.facets(dryv.OperationFacets(http=http, rpc=rpc))
    ir = compile_ir(dryv.App("facettags").groups(domain).provides(endpoint).snapshot())
    facets = ir.operations["facettags.Run"].facets
    assert facets is not None and facets.http is not None and facets.rpc is not None
    assert facets.http.tags == ["public"] and facets.http.roles == ["action", "costly"]
    assert facets.http.notes is not None and facets.http.notes[0].kind == "advice"
    assert facets.rpc.tags == ["internal"]
    with pytest.raises(dryv.AuthoringError, match="attached"):
        http.tags("late")
    domain2 = dryv.Group("facetroles")
    bad = domain2.feature("Endpoints").operation(
        "Run", dryv.Operation().facets(dryv.OperationFacets(http=dryv.Http.get("/x").roles("nope")))
    )
    with pytest.raises(Exception, match="unknown role"):
        compile_ir(dryv.App("facetroles").groups(domain2).provides(bad).snapshot())


def test_a_whole_inline_input_in_one_rest_of_binds_every_field() -> None:
    from dryv.author.http import RestOf

    group = dryv.Group("restof")
    text = group.property("Text", dryv.Property.string())

    class Patch(dryv.Input):
        a = dryv.Field(text)
        b = dryv.Field(text).optional()
        c = dryv.Field(text).optional()

    facets = dryv.OperationFacets(http=dryv.Http.patch("/x").input(body=RestOf(Patch)))
    endpoint = group.feature("F").operation("Op", dryv.Operation(input=Patch).facets(facets))
    ir = compile_ir(dryv.App("restof").groups(group).provides(endpoint).snapshot())
    http = ir.operations["restof.Op"].facets.http
    assert http is not None
    assert [item.port.field for item in http.inputs] == ["a", "b", "c"]
