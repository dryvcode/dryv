"""`Storage().lookup(by=..., order=...)` reaches the Runtime IR and the generation context."""

import pytest
from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _app(*, lookup_by_status: bool, filter_by_title: bool) -> dryv.App:
    group = dryv.Group("lookups")
    Id = group.property("Id", dryv.Property.string.uuid())
    Text = group.property("Text", dryv.Property.string())

    @group.schema("Draft", role=dryv.SchemaRole.ENTITY)
    class Draft(dryv.Schema):
        id = dryv.Field(Id)
        organization_id = dryv.Field(Id)
        status = dryv.Field(Text)
        title = dryv.Field(Text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            storage = dryv.Storage("drafts").identity(cls.id)
            if lookup_by_status:
                storage = storage.lookup(by=(cls.organization_id, cls.status), order=cls.title)
            return dryv.SchemaFacets(storage=storage)

    @dryv.shape(source=Draft)
    class DraftRow(dryv.Shape):
        title = dryv.column(Draft.title)

    class Filters(dryv.Parameters):
        organization = dryv.Parameter(Id)
        text = dryv.Parameter(Text)

    column = Draft.title if filter_by_title else Draft.organization_id
    parameter = Filters.text if filter_by_title else Filters.organization
    group.read(
        "Drafts",
        dryv.Read(Draft)
        .most(100)
        .params(Filters)
        .select(DraftRow)
        .where(lambda row, args: (row.field(column).equal(args.field(parameter)),)),
    )
    return dryv.App("lookups").groups(group)


def test_a_lookup_reaches_the_ir_with_its_fields_in_order() -> None:
    ir = compile_ir(_app(lookup_by_status=True, filter_by_title=False).snapshot())
    storage = ir.schemas["lookups.Draft"].facets.storage  # type: ignore[union-attr]
    assert storage is not None and storage.lookups is not None
    assert storage.lookups[0].by == ["organization_id", "status"]
    assert storage.lookups[0].order == ["title"]
    assert validate_runtime_ir(ir).diagnostics == []


def test_a_read_that_filters_by_nothing_a_lookup_leads_with_gets_a_warning() -> None:
    ir = compile_ir(_app(lookup_by_status=True, filter_by_title=True).snapshot())
    result = validate_runtime_ir(ir)
    assert result.valid is True
    assert [item.code for item in result.diagnostics] == ["ir.query.no_lookup"]
    assert isinstance(next(iter(ir.queries.values())), Query)


def test_a_schema_without_lookups_is_not_checked() -> None:
    ir = compile_ir(_app(lookup_by_status=False, filter_by_title=True).snapshot())
    assert validate_runtime_ir(ir).diagnostics == []


def test_a_lookup_cannot_order_by_its_own_fields() -> None:
    group = dryv.Group("lookups_bad")
    Id = group.property("Id", dryv.Property.string())

    @group.schema("Bad")
    class Bad(dryv.Schema):
        id = dryv.Field(Id)

    with pytest.raises(Exception, match="orders by fields other"):
        dryv.Storage("bad").lookup(by=Bad.id, order=Bad.id)
