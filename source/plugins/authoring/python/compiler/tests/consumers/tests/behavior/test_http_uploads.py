from __future__ import annotations

from dryv.author import PDF, dryv, megabytes
from dryv.author.http import Http, Scope
from dryv.author.http.io import MULTIPART
from dryv.compiler.modules.lowering import compile_ir


def test_multipart_sends_each_body_field_as_its_own_part() -> None:
    group = dryv.Group("uploads")
    files = group.feature("Files")
    title = group.property("Title", dryv.Property.string())
    scan = group.property("Scan", dryv.Property.file(PDF).size(max=megabytes(1)))

    @group.schema("Upload")
    class Upload(dryv.Schema):
        project = dryv.Field(title)
        name = dryv.Field(title)
        content = dryv.Field(scan)

    on_route = files.operation("OnRoute", dryv.Operation(input=Upload))
    on_route.facets(dryv.OperationFacets(http=Http.post("/{project}", req=MULTIPART)))
    on_scope = files.operation("OnScope", dryv.Operation(input=Upload))
    child = Scope("/v1", req=MULTIPART).child("/files")
    on_scope.facets(dryv.OperationFacets(http=Http.post("/{project}", scope=child)))

    ir = compile_ir(dryv.App("uploads").groups(group).snapshot())
    for name in ("uploads.OnRoute", "uploads.OnScope"):
        http = ir.operations[name].facets.http
        assert http is not None
        kinds = sorted(binding.source.kind for binding in http.inputs if binding.source)
        assert kinds == ["multipart", "multipart", "path"]
