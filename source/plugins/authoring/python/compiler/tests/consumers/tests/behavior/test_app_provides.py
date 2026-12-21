from __future__ import annotations

from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir


def test_providing_a_group_is_providing_each_of_its_operations() -> None:
    def build(whole: bool) -> str:
        group = dryv.Group("docs")
        name = group.property("Name", dryv.Property.string())

        @group.schema("Item")
        class Item(dryv.Schema):
            title = dryv.Field(name)

        save = group.operation("Save", dryv.Operation(input=Item))
        read = group.feature("Reading").operation("Read", dryv.Operation(input=Item))
        app = dryv.App("docs").groups(group)
        app = app.provides(group) if whole else app.provides(read, save)
        return compile_ir(app.snapshot()).applications["docs"].model_dump_json()

    whole = build(True)
    assert whole == build(False)
    assert "docs.Read" in whole and "docs.Save" in whole
