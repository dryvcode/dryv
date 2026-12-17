"""The filename and mediatype roles say which fields name a file and give its content type."""

from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def test_filename_and_mediatype_are_field_roles() -> None:
    group = dryv.Group("files")
    Text = group.property("Text", dryv.Property.string())
    Blob = group.property("Blob", dryv.Property.string())

    @group.schema("ExportResult")
    class ExportResult(dryv.Schema):
        content = dryv.Field(Blob)
        name = dryv.Field(Text).filename()
        kind = dryv.Field(Text).mediatype()

    ir = compile_ir(dryv.App("files").groups(group).snapshot())
    fields = ir.schemas["files.ExportResult"].fields
    assert fields["name"].filename is True
    assert fields["kind"].mediatype is True
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []
