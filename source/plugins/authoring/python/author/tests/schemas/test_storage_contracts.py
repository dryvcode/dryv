"""Public storage declarations preserve explicit placement and snapshot isolation."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import SchemaState


def test_index_options_are_authorable_without_serialized_state() -> None:
    group = dryv.Group("index_options")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Document")
    class Document(dryv.Schema):
        title = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("documents")
                .index(cls.title, operator_class="text_pattern_ops")
                .index(cls.title, method="gin", text_search="english")
                .index(cls.title, unique=True, nulls_not_distinct=True)
            )

    state = next(
        item.state
        for item in dryv.App("indexes").groups(group).snapshot().declarations
        if item.name == "Document"
    )
    assert isinstance(state, SchemaState) and state.facets is not None
    storage = state.facets.storage
    assert storage is not None and storage.indexes is not None
    assert storage.indexes[0].operator_class == "text_pattern_ops"
    assert storage.indexes[1].text_search == "english"
    assert storage.indexes[2].nulls_not_distinct is True


def test_view_only_facets_do_not_infer_physical_storage_and_capture_is_fresh() -> None:
    group = dryv.Group("storage_views")
    text = group.property("Text", dryv.Property.string())
    enabled = True
    duplicate = False

    @group.schema("Document")
    class Document(dryv.Schema):
        title = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            view = dryv.Storage.View("Titles", query=titles, materialized=True)
            return dryv.SchemaFacets(
                views=(view, view) if duplicate else (view,) if enabled else ()
            )

    titles = group.read("Titles", dryv.Read(Document).most(100).select(Document.title))
    app = dryv.App("views").groups(group)
    first = app.snapshot()
    state = next(item.state for item in first.declarations if item.name == "Document")
    assert isinstance(state, SchemaState) and state.facets is None
    assert state.views is not None and state.views["Titles"].materialized is True
    assert state.views["Titles"].lifecycle == "migrations"
    duplicate = True
    with pytest.raises(dryv.AuthoringError, match="Duplicate storage view"):
        app.snapshot()
    duplicate = False
    assert app.snapshot() == first
    enabled = False
    current = next(item.state for item in app.snapshot().declarations if item.name == "Document")
    assert isinstance(current, SchemaState) and current.views is None
    assert state.views is not None


def test_view_query_must_be_reachable_and_failed_capture_recovers() -> None:
    source = dryv.Group("view_source")
    target = dryv.Group("view_target")
    text = source.property("Text", dryv.Property.string())

    @source.schema("Document")
    class Document(dryv.Schema):
        title = dryv.Field(text)

    query = source.read("Documents", dryv.Read(Document).most(100).select(Document.title))

    label = target.property("Label", dryv.Property.string())

    @target.schema("Report")
    class Report(dryv.Schema):
        title = dryv.Field(label)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(views=(dryv.Storage.View("Report", query),))

    app = dryv.App("report").groups(target)
    with pytest.raises(dryv.AuthoringError, match="not reachable"):
        app.snapshot()
    assert app.groups(source).snapshot()


def test_invalid_index_combinations_retain_existing_authoring_diagnostics() -> None:
    group = dryv.Group("invalid_index")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Document")
    class Document(dryv.Schema):
        title = dryv.Field(text)

    with pytest.raises(dryv.AuthoringError, match="unique"):
        dryv.Storage("documents").index(Document.title, nulls_not_distinct=True)
    with pytest.raises(dryv.AuthoringError, match=r"gin|gist"):
        dryv.Storage("documents").index(Document.title, text_search="english")


def test_relation_based_reference_constraints_support_descriptions() -> None:
    group = dryv.Group("reference_descriptions")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Node")
    class Node(dryv.Schema):
        id = dryv.Field(text)
        tenant = dryv.Field(text)
        parent = dryv.Field(text).nullable()

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (dryv.relation(cls.parent, cls.id),)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("nodes")
                .references("TenantParent", through=cls.parent, match=(cls.tenant, cls.tenant))
                .describe("TenantParent", "Keep parents within the tenant")
            )

    app = dryv.App("references").groups(group)
    state = next(item.state for item in app.snapshot().declarations if item.name == "Node")
    assert isinstance(state, SchemaState) and state.facets is not None
    storage = state.facets.storage
    assert storage is not None and storage.constraints is not None
    assert storage.constraints[0].description == "Keep parents within the tenant"
    assert app.snapshot() == app.snapshot()


@pytest.mark.parametrize("event,source", [("insert", "previous"), ("delete", "current")])
def test_storage_hooks_reject_unavailable_change_rows(event: str, source: str) -> None:
    from typing import Literal, cast

    group = dryv.Group("hook_rows")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Record")
    class Record(dryv.Schema):
        id = dryv.Field(text)

    operation = group.operation("Observe", dryv.Operation(input=Record))
    value = (
        dryv.Change.previous(Record.id) if source == "previous" else dryv.Change.current(Record.id)
    )
    with pytest.raises(dryv.AuthoringError, match="unavailable change row"):
        dryv.Storage("records").hook(
            "Observe",
            operation,
            dryv.bind(operation.input.field(Record.id), value),
            event=cast(Literal["insert", "delete"], event),
            timing="before",
            coverage="managed-writes",
        )


def test_storage_hook_rejects_cross_operation_and_duplicate_bindings() -> None:
    group = dryv.Group("hook_owners")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Record")
    class Record(dryv.Schema):
        id = dryv.Field(text)

    first = group.operation("First", dryv.Operation(input=Record))
    second = group.operation("Second", dryv.Operation(input=Record))
    binding = dryv.bind(first.input.field(Record.id), dryv.Change.current(Record.id))
    with pytest.raises(dryv.AuthoringError, match="another operation"):
        dryv.Storage("records").hook(
            "Wrong", second, binding, event="insert", timing="after", coverage="all-writes"
        )
    with pytest.raises(dryv.AuthoringError, match="Duplicate"):
        dryv.Storage("records").hook(
            "Duplicate",
            first,
            binding,
            binding,
            event="insert",
            timing="after",
            coverage="all-writes",
        )


def test_rename_hints_reach_the_state() -> None:
    group = dryv.Group("renames")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Document")
    class Document(dryv.Schema):
        headline = dryv.Field(text).renamed_from("title")

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("articles").renamed_from("documents"))

    state = next(
        item.state
        for item in dryv.App("renames").groups(group).snapshot().declarations
        if item.name == "Document"
    )
    assert isinstance(state, SchemaState) and state.facets is not None
    assert state.facets.storage is not None
    assert state.facets.storage.renamed_from == "documents"
    assert state.fields["headline"].renamed_from == "title"
