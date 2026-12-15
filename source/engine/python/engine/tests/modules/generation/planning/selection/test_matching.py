from __future__ import annotations

import pytest

from dryv.engine.contracts.generation.packs import Selection, SelectionFilter, SelectionFilterClause
from dryv.engine.contracts.semantic import (
    Expression,
    ExpressionValue,
    HttpFacet,
    NumberProperty,
    Operation,
    OperationFacets,
    Schema,
    SchemaFacets,
    SchemaStorage,
    WebSurface,
)
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.generation.planning.selection import (
    IndexedSemanticSubject,
    failed_predicate,
    matches_selection,
)
from tests.support.ownership import TEST_GROUP


def test_filter_all_any_not_use_locked_classifier_semantics() -> None:
    operation = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="operation", ref="#/operations/CreateUser"),
        item=Operation(group=TEST_GROUP, role="create", tags=["public", "stable"]),
    )
    selection = Selection(
        subject="operation",
        scope="each",
        filter=SelectionFilter(
            all=SelectionFilterClause(tags=["public", "stable"], role=["create", "update"]),
            any=SelectionFilterClause(tags=["internal", "public"], role="delete"),
            not_=SelectionFilterClause(tags=["deprecated"], role="delete"),
        ),
    )

    assert matches_selection(operation, selection) is True


def test_schema_storage_and_surface_kind_are_currently_representable() -> None:
    schema = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="schema", ref="#/schemas/User"),
        item=Schema(group=TEST_GROUP, facets=SchemaFacets(storage=SchemaStorage())),
    )
    surface = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="surface", ref="#/surfaces/web"),
        item=WebSurface(),
    )

    assert matches_selection(
        schema,
        Selection(
            subject="schema",
            scope="each",
            filter=SelectionFilter(all=SelectionFilterClause(facet="storage")),
        ),
    )
    assert matches_selection(
        surface,
        Selection(
            subject="surface",
            scope="each",
            filter=SelectionFilter(all=SelectionFilterClause(kind="web")),
        ),
    )


@pytest.mark.parametrize(
    ("subject", "selection"),
    [
        (
            IndexedSemanticSubject(
                identity=SubjectIdentity(subject="schema", ref="#/schemas/User"),
                item=Schema(group=TEST_GROUP, role="request"),
            ),
            Selection(
                subject="schema",
                scope="each",
                filter=SelectionFilter(all=SelectionFilterClause(role="request")),
            ),
        ),
        (
            IndexedSemanticSubject(
                identity=SubjectIdentity(subject="operation", ref="#/operations/GetUser"),
                item=Operation(
                    group=TEST_GROUP,
                    facets=OperationFacets(http=HttpFacet(method="GET", path="/users")),
                ),
            ),
            Selection(
                subject="operation",
                scope="each",
                filter=SelectionFilter(all=SelectionFilterClause(facet="http")),
            ),
        ),
        (
            IndexedSemanticSubject(
                identity=SubjectIdentity(
                    subject="property.primitive",
                    ref="#/properties/primitives/Id",
                ),
                item=NumberProperty(group=TEST_GROUP, kind="integer", tags=["public"]),
            ),
            Selection(
                subject="property.primitive",
                scope="each",
                filter=SelectionFilter(all=SelectionFilterClause(tags=["public"])),
            ),
        ),
    ],
)
def test_classifiers_locked_by_the_pack_contract_now_match_runtime_ir(
    subject: IndexedSemanticSubject,
    selection: Selection,
) -> None:
    assert matches_selection(subject, selection)


def test_role_mismatch_does_not_match() -> None:
    subject = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="schema", ref="#/schemas/User"),
        item=Schema(group=TEST_GROUP, role="entity"),
    )
    selection = Selection(
        subject="schema",
        scope="each",
        filter=SelectionFilter(all=SelectionFilterClause(role="request")),
    )
    assert not matches_selection(subject, selection)


def test_expression_tags_are_selectable_now_that_expressions_are_declarations() -> None:
    tagged = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="expression", ref="#/expressions/pricing.IsExpensive"),
        item=Expression(
            group=TEST_GROUP,
            tags=["public"],
            value=ExpressionValue.model_validate({"value": True}),
        ),
    )
    selection = Selection(
        subject="expression",
        scope="each",
        filter=SelectionFilter(all=SelectionFilterClause(tags=["public"])),
    )

    assert matches_selection(tagged, selection)


def test_failed_predicate_names_the_clause_and_classifier() -> None:
    operation = IndexedSemanticSubject(
        identity=SubjectIdentity(subject="operation", ref="#/operations/CreateUser"),
        item=Operation(group=TEST_GROUP, role="create"),
    )

    def failed(value: SelectionFilter) -> str | None:
        return failed_predicate(
            operation, Selection(subject="operation", scope="each", filter=value)
        )

    assert failed(SelectionFilter(all=SelectionFilterClause(role="delete"))) == "all.role"
    assert failed(SelectionFilter(any=SelectionFilterClause(role="delete"))) == "any"
    assert failed(SelectionFilter(not_=SelectionFilterClause(role="create"))) == "not.role"


def test_background_selects_durable_jobs_only() -> None:
    from dryv.engine.contracts.semantic.behavior.operations import BackgroundJob, Execution

    selection = Selection(
        subject="operation",
        scope="all",
        filter=SelectionFilter(all=SelectionFilterClause(background=True, relayed=False)),
    )
    identity = SubjectIdentity(subject="operation", ref="#/operations/Export")
    for job in (None, BackgroundJob()):
        operation = Operation(group=TEST_GROUP, execution=Execution(mode="async", job=job))
        assert matches_selection(IndexedSemanticSubject(identity, operation), selection) == (
            job is not None
        )
        assert not matches_selection(
            IndexedSemanticSubject(identity, operation, relayed=True), selection
        )
