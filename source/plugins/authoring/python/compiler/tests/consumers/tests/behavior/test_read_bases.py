"""An abstract read compiles to an IR parent over the same root; the Engine resolves it once."""

from typing import Any

import pytest
from dryv.author import dryv
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.base_resolution import resolve_bases
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _schemas() -> tuple[dryv.Group, Any, Any, Any]:
    group = dryv.Group("read_bases")
    Id = group.property("Id", dryv.Property.string.uuid())
    Text = group.property("Text", dryv.Property.string())

    @group.schema("Draft", role=dryv.SchemaRole.ENTITY)
    class Draft(dryv.Schema):
        id = dryv.Field(Id)
        title = dryv.Field(Text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("drafts"))

    class Filters(dryv.Parameters):
        text = dryv.Parameter(Text)

    @dryv.shape(source=Draft)
    class Row(dryv.Shape):
        title = dryv.column(Draft.title)

    return group, Draft, Filters, Row


def test_a_child_read_extends_an_abstract_read_over_the_same_schema() -> None:
    group, Draft, Filters, Row = _schemas()
    base = group.read(
        "Titled",
        dryv.Read(Draft)
        .most(100)
        .params(Filters)
        .where(lambda row, args: (row.field(Draft.title).equal(args.field(Filters.text)),))
        .abstract(),
    )
    group.read("Titles", dryv.Read(Draft).most(100).extends(base).select(Row))
    ir = compile_ir(dryv.App("read_bases").groups(group).snapshot())
    assert ir.queries["read_bases.Titled"].abstract is True  # type: ignore[union-attr]
    child = ir.queries["read_bases.Titles"]
    assert child.extends is not None and child.extends.ref == "#/queries/read_bases.Titled"  # type: ignore[union-attr]
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []
    effective = resolve_bases(ir).queries["read_bases.Titles"]
    assert "text" in effective.parameters and len(effective.where) == 1  # type: ignore[union-attr]
    assert "read_bases.Titled" not in resolve_bases(ir).queries


def test_a_base_selects_nothing_and_a_child_extends_only_a_base_of_its_schema() -> None:
    group, Draft, _, Row = _schemas()
    with pytest.raises(AuthoringError, match="selects nothing"):
        dryv.Read(Draft).most(100).select(Row).abstract()
    concrete = group.read("Concrete", dryv.Read(Draft).most(100).select(Row))
    with pytest.raises(AuthoringError, match="abstract read"):
        dryv.Read(Draft).most(100).extends(concrete)
