from __future__ import annotations

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.behavior.behavior import event as native_event
from dryv.author.modules.behavior.behavior import failure as native_failure
from dryv.author.modules.behavior.behavior import operation as native_operation
from dryv.author.modules.behavior.behavior import policy as native_policy
from dryv.author.modules.behavior.expressions import value as native_value
from dryv.author.modules.behavior.orchestration import operation_step as native_operation_step
from dryv.author.modules.behavior.orchestration import workflow as native_workflow
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.author.workflow import Call, Workflow
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_feature_owned_declarations_and_failure_payload_match_official_sdk() -> None:
    group = dryv.Group("owned")
    feature = group.feature("Catalog")
    text = feature.property("Text", dryv.Property.string())

    @feature.schema("Message")
    class Message(dryv.Schema):
        title = dryv.Field(text)

    rule = feature.expression("Allowed", dryv.expression.value(True))
    feature.policy("Policy", rule=rule)
    feature.failure("Rejected", "REJECTED", payload=Message, description="Rejected request")
    feature.event("Changed", dryv.Event(payload=Message).delivery(dryv.GUARANTEED))
    endpoint = feature.operation("Echo", dryv.Operation(input=Message, output=Message))
    flow = Workflow()
    ping = feature.operation("Ping", dryv.Operation())
    step = Call(ping)
    flow.step("ping", step).start(step)
    feature.workflow("Flow", flow)
    actual = compile_ir(dryv.App("owned").groups(group).provides(endpoint, ping).snapshot())

    official = native_dryv.group("owned")
    owner = official.feature("Catalog")
    values = owner.properties({"Text": native_prop.string()})
    models = owner.schemas({"Message": native_schema({"title": native_field(values.Text)})})
    expressions = owner.expressions({"Allowed": native_value(True)})
    owner.policies({"Policy": native_policy().rule(expressions.Allowed)})
    owner.failures(
        {
            "Rejected": native_failure("REJECTED")
            .payload(models.Message)
            .description("Rejected request")
        }
    )
    owner.events({"Changed": native_event().payload(models.Message).delivery("at-least-once")})
    operations = owner.operations(
        {
            "Echo": native_operation().inputs(models.Message).outputs(models.Message),
            "Ping": native_operation(),
        }
    )
    workflow = (
        native_workflow().steps({"ping": native_operation_step(operations.Ping)}).start("ping")
    )
    owner.workflows({"Flow": workflow})
    expected = compile_ir(
        native_dryv.app("owned")
        .groups(official)
        .provides(operations.Echo, operations.Ping)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    state = dryv.App("owned").groups(group).provides(endpoint, ping).snapshot()
    assert all(
        getattr(item.state, "feature", None) is not None
        for item in state.declarations
        if item.registry != "features"
    )


def test_metadata_owners_and_document_info_match_typescript(tmp_path: Path) -> None:
    import sys

    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    source = tmp_path / "author.py"
    source.write_text(
        "from dryv.author import dryv, Explanation\n"
        "Kind = Explanation.Kind\n"
        "group = dryv.group('metadata').description('A domain').tags('domain').explain(Kind.HINT, 'Domain guidance')\n"
        "feature = group.feature('Entries').description('An entry feature').tags('feature').explain(Kind.HINT, 'Feature guidance')\n"
        "Text = feature.property('Text', dryv.Property.string().description('Text value').tags('value').explain(Kind.HINT, 'Value guidance'))\n"
        "@feature.schema('Entry', description='An entry', tags=('record',), explanations=(Explanation(Kind.HINT, 'Entry guidance'),))\n"
        "class Entry(dryv.Schema):\n"
        "    title = dryv.Field(Text).description('Title field').tags('field').explain(Kind.WARNING, 'Field guidance')\n"
        "app = dryv.App('metadata').groups(group).description('An application').tags('app').explain(Kind.HINT, 'Application guidance').info(title='Metadata', version='1.2.3', description='Document metadata')\n"
    )
    actual = compile_ir(
        capture_author_entrypoint(str(source), python_executable=sys.executable).state
    )
    parity = tmp_path / "typescript"
    parity.mkdir()
    expected = typescript_example(parity, "metadata")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert actual.info.description == "Document metadata"
    assert actual.applications["metadata"].description == "An application"


def test_enum_member_metadata_preserves_enum_types_and_canonical_meaning(tmp_path: Path) -> None:
    from enum import Enum

    from dryv.author.property import Member

    class Status(Enum):
        DRAFT = "draft"
        PUBLISHED = "published"

    group = dryv.Group("enumeration")
    group.property(
        "Status",
        dryv.Property.enum(
            Status,
            members=(
                Member(Status.DRAFT, title="Draft", description="Still being edited"),
                Member(Status.PUBLISHED, title="Published"),
            ),
        ).ordered(),
    )
    actual = compile_ir(dryv.App("enumeration").groups(group).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "enumeration")
    )
    with pytest.raises(dryv.AuthoringError, match="Duplicate enum metadata"):
        dryv.Property.enum(Status, members=(Member(Status.DRAFT), Member(Status.DRAFT)))
    with pytest.raises(dryv.AuthoringError, match="title must not be empty"):
        Member(Status.DRAFT, title=" ")


def test_failed_facet_attachment_does_not_claim_other_configuration() -> None:
    scheduled = dryv.Schedule(dryv.Interval(60))
    dryv.Operation().facets(dryv.OperationFacets(schedule=scheduled))
    fresh = dryv.Http.post("/fresh")
    other = dryv.Operation()
    with pytest.raises(dryv.AuthoringError, match="different operation"):
        other.facets(dryv.OperationFacets(http=fresh, schedule=scheduled))
    fresh.description("Still configurable")
    other.facets(dryv.OperationFacets(http=fresh))
    assert other.raw.to_state().facets.http is not None


def test_numeric_format_metadata_does_not_change_numeric_value_contracts(tmp_path: Path) -> None:
    domain = dryv.Group("numericformat")
    domain.property(
        "Score", dryv.Property.integer().format("score").range(min=0, max=100).multiple_of(5)
    )
    domain.property("Weight", dryv.Property.number.decimal(precision=12, scale=3).format("weight"))
    actual = compile_ir(dryv.App("numericformat").groups(domain).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "numericformat")
    )
    with pytest.raises(dryv.AuthoringError, match="money in major units"):
        dryv.Property.integer().format("money")
