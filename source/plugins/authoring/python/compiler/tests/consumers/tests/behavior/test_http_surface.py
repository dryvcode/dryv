"""Both authors give files, documents, streams, responses and credentials the same meaning."""

from pathlib import Path

from dryv.author import PDF, AppFacets, dryv
from dryv.author.http import Bearer, Cookie, Http, empty, json_lines, json_seq, problem, respond
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_the_http_surface_matches_typescript(tmp_path: Path) -> None:
    group = dryv.Group("edge")
    sessions = group.feature("Sessions")
    token = group.property("Token", dryv.Property.string())
    group.property("Scan", dryv.Property.file(PDF, size=1000))

    @group.schema("Result")
    class Result(dryv.Schema):
        session = dryv.Field(token).optional()
        device = dryv.Field(token).optional()
        hidden = dryv.Field(token).optional()

    group.property("Payload", dryv.Property.json(Result))

    sign_in = sessions.operation("SignIn", dryv.Operation(output=Result))
    session = Cookie("session", maxage=60)
    sign_in.facets(
        dryv.OperationFacets(
            http=Http.post("/sign-in")
            .output(sign_in.output, respond(200, exclude=(Result.hidden,)))
            .auth(session, Bearer())
            .issue(session, Result.session)
            .issue(Cookie("device", maxage=86400), Result.device)
            .clear(Cookie("pending"))
            .any_origin()
        )
    )
    tail = sessions.operation("Tail", dryv.Operation(output=token))
    tail.streams(tail.output)
    tail.facets(
        dryv.OperationFacets(http=Http.get("/tail").output(tail.output, respond(200, json_lines())))
    )
    drop = sessions.operation("Drop", dryv.Operation(output=token))
    drop.facets(dryv.OperationFacets(http=Http.delete("/drop").output(drop.output, empty())))

    report = sessions.operation("Report", dryv.Operation(output=token))
    report.facets(
        dryv.OperationFacets(
            http=Http.get("/report").output(report.output, respond(200, json_seq(), problem()))
        )
    )

    app = dryv.App("edge").groups(group).facets(AppFacets())
    ir = compile_ir(app.snapshot())
    route = ir.operations["edge.SignIn"].facets.http
    assert route is not None
    assert [(item.cookie.name, item.cookie.max_age, item.field) for item in route.issue] == [
        ("session", 60, "session"),
        ("device", 86400, "device"),
    ]
    assert semantic_ir_digest(ir) == semantic_ir_digest(typescript_example(tmp_path, "httpsurface"))
