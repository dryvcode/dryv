from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from dryv.author import AUTHOR_REPRESENTATION_VERSION, AUTHOR_VERSION
from dryv.author.contracts import (
    ApplicationState,
    AuthorState,
    DeclarationIdentity,
    DeclRef,
    GroupState,
    InfoState,
    RegisteredApplication,
    RegisteredGroup,
)
from dryv.author.modules.snapshot.encode import encode_snapshot

from dryv.compiler.contracts.diagnostics import ProjectPythonError
from dryv.compiler.modules.lowering import compile_document
from dryv.compiler.modules.snapshot.decode import parse_capture_payload


def snapshot(name: str) -> AuthorState:
    group = DeclarationIdentity("domain")
    return AuthorState(
        representation_version=AUTHOR_REPRESENTATION_VERSION,
        author_version=AUTHOR_VERSION,
        key=name,
        info=InfoState(title=name, version="1"),
        groups=(RegisteredGroup("domain", group, GroupState()),),
        declarations=(),
        stores={},
        root_applications=(
            RegisteredApplication(
                name=name,
                identity=DeclarationIdentity(name),
                state=ApplicationState(groups=(DeclRef("group", group),)),
            ),
        ),
    )


def payload(state: AuthorState) -> str:
    return json.dumps(
        {
            "authorVersion": AUTHOR_VERSION,
            "authorRepresentation": AUTHOR_REPRESENTATION_VERSION,
            "state": encode_snapshot(state),
        },
        sort_keys=True,
    )


def test_typed_snapshot_codec_preserves_meaning_and_shared_identity() -> None:
    original = snapshot("codec")
    captured = parse_capture_payload(payload(original), "python").state
    assert captured.root_applications[0].state.groups[0].identity is captured.groups[0].identity
    assert captured.groups[0].identity is not original.groups[0].identity
    assert compile_document(captured) == compile_document(original)
    assert encode_snapshot(original) == encode_snapshot(snapshot("codec"))


def test_parallel_captures_never_share_identity_tables() -> None:
    def capture(index: int) -> AuthorState:
        return parse_capture_payload(payload(snapshot(f"app-{index}")), "python").state

    with ThreadPoolExecutor(max_workers=4) as executor:
        captured = list(executor.map(capture, range(24)))
    assert len({id(state.groups[0].identity) for state in captured}) == 24
    assert all(
        state.root_applications[0].state.groups[0].identity is state.groups[0].identity
        for state in captured
    )


@pytest.mark.parametrize(
    "invalid",
    (
        "not-json",
        "[]",
        '{"authorVersion":1,"authorRepresentation":"x"}',
        '{"authorVersion":"x","authorRepresentation":"x","state":{"$type":"builtins:object"}}',
    ),
)
def test_snapshot_parser_rejects_invalid_envelopes_and_arbitrary_types(invalid: str) -> None:
    with pytest.raises(ProjectPythonError):
        parse_capture_payload(invalid, "python")


def test_conflicting_identity_labels_are_not_silently_adopted() -> None:
    text = payload(snapshot("codec"))
    assert text.count('"$label": "domain"') == 2
    text = text.replace('"$label": "domain"', '"$label": "foreign"', 1)
    with pytest.raises(ProjectPythonError, match="identity"):
        parse_capture_payload(text, "python")


def test_snapshot_field_types_are_validated_at_the_parsing_boundary() -> None:
    text = payload(snapshot("codec"))
    assert '"title": "codec"' in text
    corrupted = text.replace('"title": "codec"', '"title": 42', 1)
    with pytest.raises(ProjectPythonError, match=r"InfoState\.title"):
        parse_capture_payload(corrupted, "python")


def test_closed_snapshot_registry_accepts_existing_deferred_relationship_contract() -> None:
    from dryv.author import dryv
    from dryv.author.contracts import SchemaState

    group = dryv.Group("deferred_codec")
    identifier = group.property("Id", dryv.Property.string.uuid())

    @group.schema("Import")
    class Import(dryv.Schema):
        foreign_id = dryv.Field(identifier).defer("external.User.id", reason="Pending contract")

    original = dryv.App("deferred_codec").groups(group).snapshot()
    captured = parse_capture_payload(payload(original), "python").state
    state = next(item.state for item in captured.declarations if item.name == "Import")
    assert isinstance(state, SchemaState)
    assert state.fields["foreign_id"].deferred_relation is not None
    assert state.fields["foreign_id"].deferred_relation.target == "external.User.id"
    assert state.fields["foreign_id"].deferred_relation.reason == "Pending contract"


def test_snapshot_codec_preserves_query_selection_and_calculated_defaults() -> None:
    from dryv.author import dryv
    from dryv.author.contracts import SchemaState

    group = dryv.Group("query_codec")
    text = group.property("Text", dryv.Property.string())
    label = group.computation("Label", dryv.expression.value("Untitled"))

    @group.schema("Record")
    class Record(dryv.Schema):
        title = dryv.Field(text).default(label).query(select=dryv.Selection.OPTIONAL)

    captured = parse_capture_payload(
        payload(dryv.App("query_codec").groups(group).snapshot()), "python"
    ).state
    schema = next(item.state for item in captured.declarations if item.name == "Record")
    expression = next(item for item in captured.declarations if item.name == "Label")
    assert isinstance(schema, SchemaState)
    field = schema.fields["title"]
    assert field.query is not None and field.query.select == "optional"
    assert isinstance(field.default, DeclRef)
    assert field.default.identity is expression.identity
