"""Independent evidence for advanced values, full query contracts and orchestration."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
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
from dryv.author.modules.composition.composition import store as native_store
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.foundation.properties import CompositeProperty
from dryv.author.modules.foundation.properties import TypeParameter as OfficialParameter
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.interaction.theme import theme as native_theme
from dryv.author.modules.interaction.theme import theme_mode as native_theme_mode
from dryv.author.modules.interaction.theme import token as native_token
from dryv.author.modules.persistence.queries import read_query as native_read_query
from dryv.author.modules.persistence.transactions import TransactionInput
from dryv.author.modules.persistence.transactions import (
    transaction_query as native_transaction_query,
)
from dryv.author.modules.schema.schemas import change_binding as native_change_binding
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.author.modules.schema.schemas import storage as native_storage
from dryv.author.query import Argument, Parameter, Parameters, QueryValue
from dryv.author.read import Read
from dryv.author.theme import Color, Mode, Theme, Token, Tokens
from dryv.author.workflow import Call, Port, Ports, Workflow
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.serialization import semantic_ir_digest


def test_advanced_properties_match_independent_official_declarations() -> None:
    group = dryv.Group("advanced")
    text = group.property("Text", dryv.Property.string())
    count = group.property("Count", dryv.Property.number.uint16())

    class Address(dryv.Composite):
        street = dryv.Field(text)
        number = dryv.Field(count).optional()

    group.property("Address", dryv.Property.composite(Address))
    group.property("Labels", dryv.Property.record(text, count))
    group.property("Pair", dryv.Property.tuple(text, count))
    group.property("Created", dryv.Property.temporal.instant().precision("millisecond").past())
    actual = compile_ir(dryv.App("advanced").groups(group).snapshot())

    official = native_dryv.group("advanced")
    values = official.properties(
        {"Text": native_prop.string(), "Count": native_prop.number.uint16()}
    )
    official.properties(
        {
            "Address": native_prop.composite(
                {
                    "street": native_field(values.Text),
                    "number": native_field(values.Count).optional(),
                }
            ),
            "Labels": native_prop.record(values.Text, values.Count),
            "Pair": native_prop.tuple(values.Text, values.Count),
            "Created": native_prop.temporal.instant().precision("millisecond").past(),
        }
    )
    expected = compile_ir(native_dryv.app("advanced").groups(official).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_query_parameters_predicates_order_and_pagination_match_official(tmp_path: Path) -> None:
    group = dryv.Group("reporting")
    text = group.property("Text", dryv.Property.string())
    count = group.property("Count", dryv.Property.integer())

    @group.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        name = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items").identity(cls.name))

    class Database(dryv.Stores):
        main = dryv.Store("main")

    class Search(Parameters):
        name = Parameter(text)
        limit = Parameter(count)
        offset = Parameter(count)

    group.read(
        "Items",
        Read(Item)
        .params(Search)
        .where(lambda row, args: (row.field(Item.name).equal(args.field(Search.name)),))
        .select(Item.name)
        .order(lambda row: (row.field(Item.name).order(),))
        .page(limit=Search.limit, offset=Search.offset, maximum=100),
    )
    actual = compile_ir(dryv.App("reporting").groups(group).stores(Database).snapshot())

    official = native_dryv.group("reporting")
    values = official.properties(
        {"Text": native_prop.string(), "Count": native_prop.number.integer()}
    )
    models = official.schemas(
        {
            "Item": native_schema({"name": native_field(values.Text)})
            .role("entity")
            .facets(storage=native_storage("items").primary_key("name"))
        }
    )
    query = native_read_query(models.Item).params(
        {"name": values.Text, "limit": values.Count, "offset": values.Count}
    )
    query.where(lambda row, args: (row.column(models.Item.field("name")).eq(args["name"]),))
    query.select(lambda row: {"name": row.column(models.Item.field("name"))})
    query.order_by(lambda row: (row.column(models.Item.field("name")).order("asc"),))
    query.page(limit="limit", offset="offset", max_limit=100)
    official.queries({"Items": query})
    official.facets(storage_store="main")
    expected = compile_ir(
        native_dryv.app("reporting").groups(official).stores({"main": native_store()}).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(typescript_example(tmp_path, "query"))


def test_query_symbols_cannot_escape_callbacks_or_cross_parameter_owners() -> None:
    group = dryv.Group("scope")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    class Search(Parameters):
        name = Parameter(text)

    class Other(Parameters):
        name = Parameter(text)

    read = Read(Item).params(Search)
    with pytest.raises(native_AuthoringError, match="different declaration"):
        read.where(lambda row, args: (row.field(Item.name).equal(args.field(Other.name)),))
    symbols: list[tuple[QueryValue[str], Argument[str]]] = []

    def remember(row: dryv.Row, args: dryv.Arguments) -> tuple[dryv.Predicate, ...]:
        symbols.append((row.field(Item.name), args.field(Search.name)))
        return ()

    read.where(remember)
    with pytest.raises(native_AuthoringError, match="escaped"):
        symbols[0][0].equal(symbols[0][1])


def test_typed_workflow_matches_official_and_snapshots_are_fresh(tmp_path: Path) -> None:
    group = dryv.Group("flow")
    message_text = group.property("Text", dryv.Property.string())

    @group.schema("Message")
    class Message(dryv.Schema):
        text = dryv.Field(message_text)

    operation = group.operation("Echo", dryv.Operation(input=Message, output=Message))

    class Request(Ports):
        message = Port(Message)

    class Response(Ports):
        message = Port(Message)

    flow = Workflow(inputs=Request, outputs=Response)
    echo = Call(operation).input(operation.input, flow.input(Request.message))
    flow.step("echo", echo).start(echo).output(Response.message, echo.output(operation.output))
    group.workflow("EchoFlow", flow)
    app = dryv.App("flow").groups(group).provides(operation)
    state = app.snapshot()
    actual = compile_ir(state)
    assert semantic_ir_digest(compile_ir(app.snapshot())) == semantic_ir_digest(actual)
    assert semantic_ir_digest(
        compile_ir(replace(state, declarations=tuple(reversed(state.declarations))))
    ) == semantic_ir_digest(actual)

    official = native_dryv.group("flow")
    values = official.properties({"Text": native_prop.string()})
    models = official.schemas({"Message": native_schema({"text": native_field(values.Text)})})
    operations = official.operations(
        {"Echo": native_operation().inputs(models.Message).outputs(models.Message)}
    )
    workflow = native_workflow().inputs(message=models.Message).outputs(message=models.Message)
    step = native_operation_step(operations.Echo).input(0, workflow.input(0))
    workflow.steps({"echo": step}).start("echo").bind_output(0, step.output(0))
    official.workflows({"EchoFlow": workflow})
    expected = compile_ir(
        native_dryv.app("flow").groups(official).provides(operations.Echo).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "workflow")
    )


def test_theme_tokens_aliases_and_modes_match_official(tmp_path: Path) -> None:
    class Brand(Tokens):
        white = Token.color("#ffffff")
        black = Token.color("#000000")
        background = Token.alias(white)
        spacing = Token.dimension(8)

    group = dryv.Group("theme")
    group.theme(
        "Brand",
        Theme(
            Brand,
            roles={"surface.background": Brand.background},
            modes={"dark": Mode({"surface.background": Brand.black}, scheme="dark")},
        ),
    )
    actual = compile_ir(dryv.App("theme").groups(group).snapshot())
    official = native_dryv.group("theme")
    official.themes(
        {
            "Brand": native_theme(
                {
                    "white": native_token.color("#ffffff"),
                    "black": native_token.color("#000000"),
                    "background": native_token.alias("color", "white"),
                    "spacing": native_token.dimension(8),
                },
                {"surface.background": "background"},
                {"dark": native_theme_mode({"surface.background": "black"}, color_scheme="dark")},
            )
        }
    )
    expected = compile_ir(native_dryv.app("theme").groups(official).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(typescript_example(tmp_path, "theme"))


def test_theme_rejects_alias_cycles_and_foreign_collections() -> None:
    class Cycle(Tokens):
        first: Token[Color] = Token.alias(lambda: Cycle.second)
        second: Token[Color] = Token.alias(lambda: Cycle.first)

    group = dryv.Group("cycle")
    group.theme("Cycle", Theme(Cycle, roles={}))
    with pytest.raises(native_AuthoringError, match="alias cycle"):
        dryv.App("cycle").groups(group).snapshot()

    class Other(Tokens):
        black = Token.color("black")

    class Local(Tokens):
        black = Token.alias(Other.black)

    local = dryv.Group("foreign_tokens")
    local.theme("Local", Theme(Local, roles={}))
    with pytest.raises(native_AuthoringError, match="not in this collection"):
        dryv.App("foreign_tokens").groups(local).snapshot()


@pytest.mark.parametrize("name", ["advanced", "reporting", "approval", "interaction"])
def test_capability_examples_compile_through_real_subprocess(name: str) -> None:
    import sys
    from pathlib import Path

    from dryv.compiler.modules.execution.project import capture_author_entrypoint
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    path = Path(__file__).resolve().parents[1] / f"{name}_author.py"
    state = capture_author_entrypoint(str(path), python_executable=sys.executable).state
    actual = compile_ir(state)
    assert validate_runtime_ir(actual).valid
    repeated = capture_author_entrypoint(str(path), python_executable=sys.executable).state
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(repeated))


def test_failed_workflow_capture_does_not_poison_later_snapshots() -> None:
    group = dryv.Group("retryflow")
    endpoint = group.operation("Ping", dryv.Operation())
    local = Workflow()
    foreign = Workflow()
    step = Call(endpoint)
    foreign.step("foreign", step).start(step)
    local.start(step)
    group.workflow("Local", local)
    app = dryv.App("retryflow").groups(group).provides(endpoint)
    with pytest.raises(native_AuthoringError, match="local start"):
        app.snapshot()
    correct = Call(endpoint)
    local.step("correct", correct).start(correct)
    first = compile_ir(app.snapshot())
    assert semantic_ir_digest(first) == semantic_ir_digest(compile_ir(app.snapshot()))
    with pytest.raises(native_AuthoringError, match="reused"):
        Workflow().step("reuse", correct)


def test_cross_workflow_values_fail_even_with_identical_port_declarations() -> None:
    from capability_examples.approval import RequestPort, Reserve

    group = dryv.Group("foreignflow")
    first = Workflow(inputs=RequestPort)
    second = Workflow(inputs=RequestPort)
    call = Call(Reserve).input(Reserve.input, first.input(RequestPort.request))
    second.step("call", call).start(call)
    group.workflow("Second", second)
    with pytest.raises(native_AuthoringError, match="another workflow"):
        dryv.App("foreignflow").groups(group).snapshot()


def test_interaction_contexts_are_typed_and_owned_by_one_view() -> None:
    from dryv.author.interaction import Invoke, View

    from capability_examples.interaction import Id

    group = dryv.Group("viewcontext")

    class Arguments(dryv.Input):
        id = dryv.Field(Id)

    class Context(dryv.Context):
        id = dryv.slot(Id)

    endpoint = group.operation("Show", dryv.Operation(input=Arguments))
    first = View(contexts=Context)
    second = View(contexts=Context)
    wrong = Invoke(endpoint).bind(endpoint.input.field(Arguments.id), first.context(Context.id))
    second.part("show", wrong)
    group.view("Second", second)
    with pytest.raises(native_AuthoringError, match="another view"):
        dryv.App("viewcontext").groups(group).snapshot()
    with pytest.raises(native_AuthoringError, match="reused"):
        first.part("reuse", wrong)


def test_generic_arity_and_unbound_parameters_are_author_errors() -> None:
    from dryv.author.type import Parameter, Type

    group = dryv.Group("generic")
    text = group.property("Text", dryv.Property.string())
    item = Parameter("T")
    other = Parameter("Other")
    with pytest.raises(native_AuthoringError, match="undeclared"):
        group.generic("Bad", parameters=(item,), body=Type.parameter(other).array())
    generic = group.generic(
        "List", parameters=(item,), body=Type.object({"items": Type.parameter(item).array()})
    )
    with pytest.raises(native_AuthoringError, match="every parameter"):
        generic.apply()
    with pytest.raises(native_AuthoringError, match="every parameter"):
        generic.apply(Type.parameter(item))
    group.property("TextList", generic.apply(Type.ref(text)))
    actual = compile_ir(dryv.App("generic").groups(group).snapshot())
    official = native_dryv.group("generic")
    values = official.properties({"Text": native_prop.string()})

    # The official callback defines T; field arrays in the generic body encode the same type.
    def page(parameter: OfficialParameter) -> CompositeProperty:
        return native_prop.composite({"items": native_field(parameter).array()})

    definition = native_prop.generic.define(page)
    registered = official.properties({"List": definition})
    official.properties({"TextList": native_prop.generic.apply(registered.List, (values.Text,))})
    expected = compile_ir(native_dryv.app("generic").groups(official).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def typescript_example(tmp_path: Path, name: str) -> DryvIR:
    from tests.test_preview import REPO, ROOT, typescript_ir

    (tmp_path / "package.json").write_text(
        json.dumps({"name": "completion-parity", "type": "module"})
    )
    package = tmp_path / "node_modules/@dryvcode"
    package.mkdir(parents=True)
    (package / "author").symlink_to(
        REPO / "source/plugins/authoring/typescript/author", target_is_directory=True
    )
    entry = tmp_path / f"{name}.ts"
    entry.write_bytes((ROOT / "fixtures" / f"{name}.ts").read_bytes())
    checked = subprocess.run(
        [
            "bun",
            str(REPO / "node_modules/typescript/bin/tsc"),
            "--ignoreConfig",
            "--noEmit",
            "--module",
            "esnext",
            "--moduleResolution",
            "bundler",
            "--target",
            "es2022",
            "--strict",
            "--types",
            "bun,node",
            "--typeRoots",
            str(REPO / "source/plugins/authoring/typescript/compiler/node_modules/@types"),
            "--esModuleInterop",
            str(entry),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert checked.returncode == 0, checked.stdout + checked.stderr
    return typescript_ir(str(entry))


def test_compensation_call_cannot_be_reused_as_another_step() -> None:
    from capability_examples.approval import Release, Reserve

    compensate = Call(Release)
    Call(Reserve).compensate(compensate)
    with pytest.raises(native_AuthoringError, match="dedicated"):
        Call(Reserve).compensate(compensate)
    with pytest.raises(native_AuthoringError, match="compensation"):
        Workflow().step("release", compensate)


def test_workflow_nested_field_paths_match_official_sdk() -> None:
    group = dryv.Group("paths")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Details")
    class Details(dryv.Schema):
        title = dryv.Field(text)

    @group.schema("Envelope")
    class Envelope(dryv.Schema):
        details = dryv.Field(Details)

    class Argument(dryv.Input):
        title = dryv.Field(text)

    class Input(Ports):
        envelope = Port(Envelope)

    class Output(Ports):
        title = Port(text)

    endpoint = group.operation("Echo", dryv.Operation(input=Argument, output=text))
    flow = Workflow(inputs=Input, outputs=Output)
    step = Call(endpoint).input(
        endpoint.input.field(Argument.title),
        flow.input(Input.envelope).field(Envelope.details).field(Details.title),
    )
    flow.step("echo", step).start(step).output(Output.title, step.output(endpoint.output))
    group.workflow("Echo", flow)
    actual = compile_ir(dryv.App("paths").groups(group).provides(endpoint).snapshot())
    official = native_dryv.group("paths")
    values = official.properties({"Text": native_prop.string()})
    details = official.schemas({"Details": native_schema({"title": native_field(values.Text)})})
    envelope = official.schemas(
        {"Envelope": native_schema({"details": native_field(details.Details)})}
    )
    operations = official.operations(
        {"Echo": native_operation().inputs(title=values.Text).outputs(values.Text)}
    )
    workflow = native_workflow().inputs(envelope=envelope.Envelope).outputs(title=values.Text)
    call = native_operation_step(operations.Echo).input(0, workflow.input(0).at("details", "title"))
    workflow.steps({"echo": call}).start("echo").bind_output(0, call.output(0))
    official.workflows({"Echo": workflow})
    expected = compile_ir(
        native_dryv.app("paths").groups(official).provides(operations.Echo).snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_long_theme_alias_chains_do_not_recurse_in_author_lowering() -> None:
    tokens: dict[str, Token[Color]] = {"base": Token.color("#ffffff")}
    previous = tokens["base"]
    for index in range(1100):
        previous = Token.alias(previous)
        tokens[f"alias{index}"] = previous
    collection: type[Tokens] = type("LongChain", (Tokens,), tokens)
    group = dryv.Group("longtheme")
    group.theme("LongChain", Theme(collection, roles={}))
    state = dryv.App("longtheme").groups(group).snapshot()
    assert len(state.declarations) == 1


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
    feature.event("Changed", dryv.Event(payload=Message))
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
    owner.events({"Changed": native_event().payload(models.Message)})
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


def test_storage_hooks_use_typed_change_sources_and_match_official_sdk() -> None:
    group = dryv.Group("hooks")
    text = group.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    class NotifyInput(dryv.Input):
        id = dryv.Field(text)

    notify = group.operation("Notify", dryv.Operation(input=NotifyInput))

    @group.schema("Record", role=dryv.SchemaRole.ENTITY)
    class Record(dryv.Schema):
        id = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("records").hook(
                    "NotifyCreated",
                    notify,
                    dryv.bind(notify.input.field(NotifyInput.id), dryv.Change.current(cls.id)),
                    event="insert",
                    timing="after-commit",
                    coverage="managed-writes",
                )
            )

    actual = compile_ir(
        dryv.App("hooks").groups(group).stores(Database).provides(notify).snapshot()
    )
    official = native_dryv.group("hooks").facets(storage_store="main")
    values = official.properties({"Text": native_prop.string()})
    operations = official.operations({"Notify": native_operation().inputs(id=values.Text)})
    official.schemas(
        {
            "Record": native_schema({"id": native_field(values.Text)})
            .role("entity")
            .facets(
                storage=native_storage("records")
                .primary_key("id")
                .hook(
                    "NotifyCreated",
                    event="insert",
                    timing="after-commit",
                    coverage="managed-writes",
                    operation=operations.Notify,
                    inputs={"id": native_change_binding("current", "id")},
                )
            )
        }
    )
    expected = compile_ir(
        native_dryv.app("hooks")
        .groups(official)
        .stores({"main": native_store()})
        .provides(operations.Notify)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert Record.id.owner is Record
    other = group.operation("Other", dryv.Operation(input=NotifyInput))
    binding = dryv.bind(other.input.field(NotifyInput.id), dryv.Change.current(Record.id))
    with pytest.raises(native_AuthoringError, match="another operation"):
        dryv.Storage("records").hook(
            "Wrong",
            notify,
            binding,
            event="insert",
            timing="after-commit",
            coverage="managed-writes",
        )
    with pytest.raises(native_AuthoringError, match="unavailable"):
        dryv.Storage("records").hook(
            "Previous",
            notify,
            dryv.bind(notify.input.field(NotifyInput.id), dryv.Change.previous(Record.id)),
            event="insert",
            timing="after-commit",
            coverage="managed-writes",
        )


def test_transaction_scalar_operation_results_match_official_sdk() -> None:
    group = dryv.Group("scalarflow")
    text = group.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @group.schema("Key")
    class Key(dryv.Schema):
        id = dryv.Field(text)

    endpoint = group.operation(
        "Provide",
        dryv.Operation(output=text).effects(reads=True, transaction=dryv.Participation.PARTICIPANT),
    )

    def steps(tx: dryv.Transaction[Key]) -> dryv.Result[Key]:
        result = tx.call("get", endpoint)
        return dryv.result(Key, dryv.bind(Key.id, result))

    group.transaction("Plan", input=Key, output=Key, steps=steps)
    actual = compile_ir(
        dryv.App("scalarflow").groups(group).stores(Database).provides(endpoint).snapshot()
    )
    official = native_dryv.group("scalarflow").facets(storage_store="main")
    values = official.properties({"Text": native_prop.string()})
    schemas = official.schemas({"Key": native_schema({"id": native_field(values.Text)})})
    operations = official.operations(
        {
            "Provide": native_operation()
            .outputs(values.Text)
            .effects(reads=("main",), transaction="participant")
        }
    )

    from dryv.author.modules.persistence.transactions import TransactionBuilder

    def build(tx: TransactionBuilder) -> TransactionInput:
        return {"id": tx.call("get", operations.Provide, {})}

    official.queries(
        {
            "Plan": native_transaction_query(store="main")
            .input(schemas.Key)
            .output(schemas.Key)
            .steps(build)
        }
    )
    expected = compile_ir(
        native_dryv.app("scalarflow")
        .groups(official)
        .stores({"main": native_store()})
        .provides(operations.Provide)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_composites_reject_schema_only_semantics_instead_of_dropping_them() -> None:
    group = dryv.Group("composite_semantics")
    text = group.property("Text", dryv.Property.string())

    class WithDefault(dryv.Composite):
        title = dryv.Field(text).default("hidden")

    with pytest.raises(native_AuthoringError, match="composite"):
        dryv.Property.composite(WithDefault)

    class WithStorage(dryv.Composite):
        title = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("wrong"))

    with pytest.raises(native_AuthoringError, match="composite"):
        dryv.Property.composite(WithStorage)


def test_explicit_null_default_presence_survives_authored_capture() -> None:
    group = dryv.Group("null_defaults")
    text = group.property("Text", dryv.Property.string())
    explicit = dryv.Field(text).nullable().default(None).spec.to_state()
    omitted = dryv.Field(text).nullable().spec.to_state()
    assert explicit.default_present and explicit.default is None
    assert not omitted.default_present and omitted.default is None


def test_omitted_null_and_literal_defaults_match_typescript_and_subprocess(tmp_path: Path) -> None:
    import sys

    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    source = tmp_path / "author.py"
    source.write_text(
        "from dryv.author import dryv\n"
        "domain = dryv.group('defaults')\n"
        "Text = domain.property('Text', dryv.Property.string())\n"
        "@domain.schema('Entry')\n"
        "class Entry(dryv.Schema):\n"
        "    omitted = dryv.Field(Text).nullable()\n"
        "    explicit = dryv.Field(Text).nullable().default(None)\n"
        "    literal = dryv.Field(Text).default('fallback')\n"
        "app = dryv.App('defaults').groups(domain)\n"
    )
    actual = compile_ir(
        capture_author_entrypoint(str(source), python_executable=sys.executable).state
    )
    parity = tmp_path / "typescript"
    parity.mkdir()
    expected = typescript_example(parity, "defaults")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    fields = actual.schemas["defaults.Entry"].fields
    assert fields["omitted"].default is None
    explicit = fields["explicit"].default
    from dryv.engine.contracts.semantic.foundation.common import CanonicalValue

    assert isinstance(explicit, CanonicalValue) and explicit.root is None
    serialized = fields["explicit"].model_dump(mode="json", by_alias=True, exclude_none=True)
    assert "default" in serialized and serialized["default"] is None


def test_tuple_arities_match_independent_typescript(tmp_path: Path) -> None:
    import sys

    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    source = tmp_path / "author.py"
    source.write_text(
        "from dryv.author import dryv\n"
        "group = dryv.group('tuples')\n"
        "Text = group.property('Text', dryv.Property.string())\n"
        "Count = group.property('Count', dryv.Property.integer())\n"
        "group.property('Single', dryv.Property.tuple(Text))\n"
        "group.property('Pair', dryv.Property.tuple(Text, Count))\n"
        "group.property('Larger', dryv.Property.tuple(Text, Count, Text, Count, Text))\n"
        "@group.schema('Batch')\n"
        "class Batch(dryv.Schema):\n"
        "    ranged = dryv.Field(Text).array(min=1, max=5)\n"
        "    pair = dryv.Field(Text).array(2)\n"
        "app = dryv.App('tuples').groups(group)\n"
    )
    actual = compile_ir(
        capture_author_entrypoint(str(source), python_executable=sys.executable).state
    )
    parity = tmp_path / "typescript"
    parity.mkdir()
    expected = typescript_example(parity, "tuples")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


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


def test_schema_invariants_are_local_fresh_contracts_with_typescript_parity(tmp_path: Path) -> None:
    from dryv.author.schema import Invariant
    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    group = dryv.Group("invariants")
    amount = group.property("Amount", dryv.Property.integer())
    calls: list[str] = []
    enabled = True

    @group.schema("Item")
    class Item(dryv.Schema):
        quantity = dryv.Field(amount)

        @classmethod
        def invariants(cls) -> tuple[Invariant, ...]:
            calls.append("invariants")
            return (
                (Invariant("Positive", positive, message="Quantity must be positive"),)
                if enabled
                else ()
            )

    class Check(dryv.Context):
        value = dryv.slot(Item)

    positive = group.expression(
        "Positive",
        contexts=Check,
        build=lambda context: dryv.expression.greater_than(
            context.field(Check.value).field(Item.quantity), dryv.expression.value(0)
        ),
    )
    app = dryv.App("invariants").groups(group)
    first = compile_ir(app.snapshot())
    enabled = False
    second = compile_ir(app.snapshot())
    assert calls == ["invariants", "invariants"]
    assert first.schemas["invariants.Item"].invariants
    assert not second.schemas["invariants.Item"].invariants
    assert semantic_ir_digest(first) == semantic_ir_digest(
        typescript_example(tmp_path, "invariants")
    )
    entry = tmp_path / "author.py"
    entry.write_text("""from dryv.author import dryv
from dryv.author.schema import Invariant

group = dryv.Group("invariants")
Amount = group.property("Amount", dryv.Property.integer())

@group.schema("Item")
class Item(dryv.Schema):
    quantity = dryv.Field(Amount)

    @classmethod
    def invariants(cls) -> tuple[Invariant, ...]:
        return (Invariant("Positive", Positive, message="Quantity must be positive"),)

class Check(dryv.Context):
    value = dryv.slot(Item)

Positive = group.expression("Positive", contexts=Check, build=lambda context:
    dryv.expression.greater_than(context.field(Check.value).field(Item.quantity), dryv.expression.value(0)))
app = dryv.App("invariants").groups(group)
""")
    captured = capture_author_entrypoint(str(entry))
    assert semantic_ir_digest(compile_ir(captured.state)) == semantic_ir_digest(first)


def test_invariant_hooks_are_local_and_failed_capture_can_recover() -> None:
    from dryv.author import AuthoringError
    from dryv.author.schema import Invariant

    domain = dryv.Group("localrules")
    text = domain.property("Text", dryv.Property.string())
    always = domain.expression("Always", dryv.expression.value(True))
    names: list[str] = []
    broken = True

    @domain.schema("Base", abstract=True)
    class Base(dryv.Schema):
        value = dryv.Field(text)

        @classmethod
        def invariants(cls) -> tuple[Invariant, ...]:
            names.append("Base")
            if broken:
                raise AuthoringError("Broken invariant hook")
            return (Invariant("Valid", always),)

    @domain.schema("Child")
    class Child(Base):
        pass

    app = dryv.App("localrules").groups(domain)
    with pytest.raises(AuthoringError, match="Broken invariant"):
        app.snapshot()
    broken = False
    ir = compile_ir(app.snapshot())
    assert names == ["Base", "Base"]
    assert ir.schemas["localrules.Base"].invariants
    assert not ir.schemas["localrules.Child"].invariants
    assert semantic_ir_digest(ir) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_invariant_contexts_remain_engine_validated_and_references_reachable() -> None:
    from dryv.author.schema import Invariant
    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    domain = dryv.Group("rulescope")
    text = domain.property("Text", dryv.Property.string())

    @domain.schema("Item")
    class Item(dryv.Schema):
        value = dryv.Field(text)

        @classmethod
        def invariants(cls) -> tuple[Invariant, ...]:
            return (Invariant("Allowed", rule),)

    class WrongContext(dryv.Context):
        other = dryv.slot(text)

    rule = domain.expression(
        "Allowed",
        contexts=WrongContext,
        build=lambda context: dryv.expression.equal(
            context.field(WrongContext.other), dryv.expression.value("yes")
        ),
    )
    with pytest.raises(AuthoringValidationError, match=r"ir\.schema\.invariant_unknown_context"):
        compile_ir(dryv.App("rulescope").groups(domain).snapshot())


def test_query_capability_defaults_expand_against_typed_targets(tmp_path: Path) -> None:
    from dryv.author.query.filter import ALL, PREFIX

    group = dryv.Group("querycapability")
    text = group.property("Text", dryv.Property.string())
    number = group.property("Number", dryv.Property.integer())
    flag = group.property("Flag", dryv.Property.boolean())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text).query(filter=(PREFIX,), sort=True, search=True)
        amount = dryv.Field(number).query(filter=ALL, sort=True)
        enabled = dryv.Field(flag).query(filter=ALL)
        optional = dryv.Field(text).nullable().optional().query(filter=ALL)

    actual = compile_ir(dryv.App("querycapability").groups(group).snapshot())
    expected = typescript_example(tmp_path, "querycapability")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert actual.schemas["querycapability.Item"].fields["name"].query is not None


def test_money_units_preserve_value_types_and_match_typescript(tmp_path: Path) -> None:
    domain = dryv.Group("money")
    domain.property("Amount", dryv.Property.number())
    domain.property("Price", dryv.Property.number.money(currency="KES", precision=18, scale=2))
    domain.property("Cents", dryv.Property.number.money(currency="KES", minor_units=True))
    domain.property("Rating", dryv.Property.number.rating(min=1, max=10))
    actual = compile_ir(dryv.App("money").groups(domain).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(typescript_example(tmp_path, "money"))
    with pytest.raises(dryv.AuthoringError, match="ISO 4217"):
        dryv.Property.number.money(currency="kes", minor_units=True)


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


def test_operation_read_bindings_use_typed_parameters_and_contexts(tmp_path: Path) -> None:
    group = dryv.Group("readbinding")
    text = group.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @group.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        name = dryv.Field(text)
        workspace = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items").identity(cls.name))

    class Input(dryv.Input):
        name = dryv.Field(text)

    class Search(dryv.Parameters):
        name = dryv.Parameter(text)
        workspace = dryv.Parameter(text)

    class Member(dryv.Context):
        workspace = dryv.slot(text)

    member = group.policy("Member", provides=Member)
    missing = group.failure("Missing", "ITEM_MISSING")
    by_name = group.read(
        "ByName",
        dryv.Read(Item)
        .params(Search)
        .where(
            lambda row, args: (
                row.field(Item.name).equal(args.field(Search.name)),
                row.field(Item.workspace).equal(args.field(Search.workspace)),
            ),
        )
        .select(Item.name, Item.workspace)
        .zero_or_one(),
    )

    @group.schema("ItemResult", query=by_name)
    class ItemResult(dryv.Schema):
        pass

    operation = dryv.Operation(input=Input, output=ItemResult).requires(member).failures(missing)
    operation.query(
        by_name,
        dryv.bind(Search.name, operation.input.field(Input.name)),
        dryv.bind(Search.workspace, member.field(Member.workspace)),
        missing=missing,
    )
    endpoint = group.feature("Reads").operation("Get", operation)
    actual = compile_ir(
        dryv.App("readbinding")
        .groups(group)
        .stores(Database)
        .provides(endpoint)
        .access_store()
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "readbinding")
    )
    assert operation.raw.to_state().inputs[0].name == "name"
    assert operation.raw.to_state().effects is None


def test_read_bindings_validate_ownership_completeness_and_recovery() -> None:
    group = dryv.Group("bindingchecks")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Record")
    class Record(dryv.Schema):
        name = dryv.Field(text)

    class Search(dryv.Parameters):
        name = dryv.Parameter(text)
        optional = dryv.Parameter(text, optional=True)

    class OtherSearch(dryv.Parameters):
        name = dryv.Parameter(text)

    read = group.read("Lookup", dryv.Read(Record).params(Search).select(Record.name))
    owner = dryv.Operation(input=Record, output=Record)
    other = dryv.Operation(input=Record)
    binding = dryv.bind(Search.name, owner.input.field(Record.name))
    with pytest.raises(dryv.AuthoringError, match="Missing read parameter"):
        owner.query(read)
    with pytest.raises(dryv.AuthoringError, match="Duplicate read parameter"):
        owner.query(read, binding, binding)
    with pytest.raises(dryv.AuthoringError, match="different read"):
        owner.query(read, dryv.bind(OtherSearch.name, owner.input.field(Record.name)))
    with pytest.raises(dryv.AuthoringError, match="different operation"):
        owner.query(read, dryv.bind(Search.name, other.input.field(Record.name)))
    assert owner.raw.to_state().query is None
    owner.query(read, binding)
    assert owner.raw.to_state().query is not None
    assert owner.raw.to_state().access.policies == ()
    assert owner.raw.to_state().effects is None

    class Member(dryv.Context):
        name = dryv.slot(text)

    class OtherMember(dryv.Context):
        name = dryv.slot(text)

    policy = group.policy("Member", provides=Member)
    with pytest.raises(dryv.AuthoringError, match="different context"):
        policy.field(OtherMember.name)


def test_lookup_example_survives_project_interpreter_capture(tmp_path: Path) -> None:
    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    from tests.test_preview import ROOT

    captured = capture_author_entrypoint(
        str(ROOT / "lookup_author.py"), python_executable=sys.executable
    )
    actual = compile_ir(captured.state)
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "readbinding")
    )
    assert actual.schemas["readbinding.ItemResult"].from_query is not None
    assert not actual.schemas["readbinding.ItemResult"].fields


def test_query_derived_classes_do_not_silently_discard_declared_fields() -> None:
    group = dryv.Group("derivedchecks")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    read = group.read("Names", dryv.Read(Item).select(Item.name))
    with pytest.raises(dryv.AuthoringError, match="without authored fields"):

        @group.schema("Wrong", query=read)
        class Wrong(dryv.Schema):
            name = dryv.Field(text)

    @group.schema("Valid", query=read)
    class Valid(dryv.Schema):
        pass

    from dryv.author.contracts import SchemaState

    state = next(
        item.state
        for item in dryv.App("derivedchecks").groups(group).snapshot().declarations
        if item.name == "Valid"
    )
    assert isinstance(state, SchemaState)
    assert state.from_query is not None and not state.fields


def test_array_operation_outputs_preserve_direction_and_canonical_meaning(tmp_path: Path) -> None:
    from dryv.author.http import Http, respond

    group = dryv.Group("arrayoutputs")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    endpoints = group.feature("Endpoints")
    listed = endpoints.operation("List", dryv.Operation(output=Item, array=True))
    codes = endpoints.operation("Codes", dryv.Operation(output=text, array=True))
    listed.facets(dryv.OperationFacets(http=Http.get("/items").output(listed.output, respond(200))))
    codes.facets(dryv.OperationFacets(http=Http.get("/codes").output(codes.output, respond(200))))
    app = dryv.App("arrayoutputs").groups(group).provides(listed, codes)
    actual = compile_ir(app.snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "arrayoutputs")
    )
    assert actual.operations["arrayoutputs.List"].output is not None
    assert actual.operations["arrayoutputs.Codes"].output is not None


def test_transaction_calls_carry_array_results_without_placeholder_schemas(tmp_path: Path) -> None:
    domain = dryv.Group("arrayflow")
    text = domain.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @domain.schema("Request")
    class Request(dryv.Schema):
        name = dryv.Field(text)

    @domain.schema("Item")
    class Item(dryv.Schema):
        name = dryv.Field(text)

    @domain.schema("Batch")
    class Batch(dryv.Schema):
        items = dryv.Field(Item).array()
        codes = dryv.Field(text).array()

    listed = domain.operation(
        "List",
        dryv.Operation(output=Item, array=True).effects(
            reads=True,
            transaction=dryv.Participation.PARTICIPANT,
        ),
    )
    codes = domain.operation(
        "Codes",
        dryv.Operation(output=text, array=True).effects(
            reads=True,
            transaction=dryv.Participation.PARTICIPANT,
        ),
    )

    def steps(tx: dryv.Transaction[Request]) -> dryv.Result[Batch]:
        items = tx.call("items", listed)
        values = tx.call("codes", codes)
        return dryv.result(Batch, dryv.bind(Batch.items, items), dryv.bind(Batch.codes, values))

    domain.transaction("Collect", input=Request, output=Batch, steps=steps)
    actual = compile_ir(
        dryv.App("arrayflow")
        .groups(domain)
        .stores(Database)
        .provides(listed, codes)
        .access_store()
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "arrayflow")
    )
    assert set(actual.schemas) == {"arrayflow.Request", "arrayflow.Item", "arrayflow.Batch"}


def test_interface_descriptions_and_failure_representations_match_typescript(
    tmp_path: Path,
) -> None:
    domain = dryv.Group("facetmetadata")
    unavailable = domain.failure("Unavailable", "SERVICE_UNAVAILABLE")
    endpoint = domain.feature("Endpoints").operation("Run", dryv.Operation().failures(unavailable))
    http = (
        dryv.Http.post("/run")
        .description("Run the task")
        .failure(
            unavailable,
            status=503,
            representation=dryv.xml(),
        )
    )
    websocket = dryv.WebSocket("/run").description("Task messages")
    rpc = dryv.Rpc("run").description("Run over RPC")
    schedule = dryv.Schedule(dryv.Interval(60)).description("Every minute")
    endpoint.facets(
        dryv.OperationFacets(http=http, websocket=websocket, rpc=rpc, schedule=schedule)
    )
    actual = compile_ir(dryv.App("facetmetadata").groups(domain).provides(endpoint).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "facetmetadata")
    )
    for facet in (http, websocket, rpc, schedule):
        with pytest.raises(dryv.AuthoringError, match="attached"):
            facet.description("Too late")
    with pytest.raises(dryv.AuthoringError, match="different operation"):
        dryv.Operation().facets(dryv.OperationFacets(schedule=schedule))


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


def test_composite_rules_keep_their_distinct_canonical_contract(tmp_path: Path) -> None:
    domain = dryv.Group("compositerules")
    text = domain.property("Text", dryv.Property.string())
    valid = domain.expression("Valid", dryv.expression.value(True))

    class Address(dryv.Composite):
        street = dryv.Field(text)

    domain.property("Address", dryv.Property.composite(Address, invariants=(valid,)))
    actual = compile_ir(dryv.App("compositerules").groups(domain).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "compositerules")
    )

    class Invalid(dryv.Composite):
        street = dryv.Field(text)

        @classmethod
        def invariants(cls) -> tuple[dryv.Invariant, ...]:
            return (dryv.Invariant("Ignored", valid, message="Do not discard this"),)

    with pytest.raises(dryv.AuthoringError, match="Composite invariants use expression handles"):
        dryv.Property.composite(Invalid)


def test_intrinsic_fields_preserve_canonical_types_without_extra_properties(tmp_path: Path) -> None:
    from dryv.author.schema.geometry import POINT, XYZ

    domain = dryv.Group("intrinsic")

    @domain.schema("Payload")
    class Payload(dryv.Schema):
        unknown = dryv.Field.unknown()
        dynamic = dryv.Field.dynamic().optional()
        position = dryv.Field.geometry(shape=POINT, srid=4326, axes=XYZ, geography=True)

    actual = compile_ir(dryv.App("intrinsic").groups(domain).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "intrinsic")
    )
    assert not any(actual.properties.model_dump().values())
    with pytest.raises(dryv.AuthoringError, match="SRID"):
        dryv.Field.geometry(shape=POINT, srid=-1)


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


def test_union_variants_and_generic_union_bodies_match_typescript(tmp_path: Path) -> None:
    from dryv.author.property import Variant
    from dryv.author.type import Parameter, Type

    domain = dryv.Group("uniontypes")
    address_kind = domain.property("AddressKind", dryv.Property.literal("address"))
    email_kind = domain.property("EmailKind", dryv.Property.literal("email"))
    pickup_kind = domain.property("PickupKind", dryv.Property.literal("pickup"))
    text = domain.property("Text", dryv.Property.string())

    class Address(dryv.Composite):
        kind = dryv.Field(address_kind)
        value = dryv.Field(text)

    class Email(dryv.Composite):
        kind = dryv.Field(email_kind)
        value = dryv.Field(text)

    class Pickup(dryv.Composite):
        kind = dryv.Field(pickup_kind)
        value = dryv.Field(text)

    address = domain.property("Address", dryv.Property.composite(Address))
    email = domain.property("Email", dryv.Property.composite(Email))
    pickup = domain.property("Pickup", dryv.Property.composite(Pickup))
    domain.property(
        "Destination",
        dryv.Property.union(
            discriminant="kind",
            members=(
                Variant("address", address),
                Variant("email", email),
                Variant("pickup", pickup),
            ),
        ),
    )
    missing = domain.property("Missing", dryv.Property.literal("missing"))
    item = Parameter("T")
    maybe = domain.generic(
        "Maybe", parameters=(item,), body=Type.union(Type.parameter(item), Type.ref(missing))
    )
    domain.property("MaybeText", maybe.apply(Type.ref(text)))
    actual = compile_ir(dryv.App("uniontypes").groups(domain).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "uniontypes")
    )
    with pytest.raises(dryv.AuthoringError, match="distinct"):
        dryv.Property.union(
            discriminant="kind", members=(Variant("same", address), Variant("same", email))
        )


def test_choice_example_compiles_in_the_project_interpreter(tmp_path: Path) -> None:
    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    from tests.test_preview import ROOT

    actual = compile_ir(
        capture_author_entrypoint(
            str(ROOT / "choice_author.py"), python_executable=sys.executable
        ).state
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "uniontypes")
    )


def test_generated_fields_keep_typed_computations_and_explicit_storage(tmp_path: Path) -> None:
    domain = dryv.Group("generation")
    identifier = domain.property("Id", dryv.Property.string.uuid())
    money = domain.property("Money", dryv.Property.number.money(precision=18, scale=2))

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @domain.schema("Amounts", abstract=True)
    class Amounts(dryv.Schema):
        id = dryv.Field(identifier)
        subtotal = dryv.Field(money)

    class Calculation(dryv.Context):
        value = dryv.slot(Amounts)

    Gross = domain.computation(
        "Gross",
        contexts=Calculation,
        output=money,
        build=lambda context: dryv.expression.multiply(
            context.field(Calculation.value).field(Amounts.subtotal), dryv.expression.value(1.5)
        ),
    )

    @domain.schema("Line", role=dryv.SchemaRole.ENTITY)
    class Line(Amounts):
        gross = dryv.Field(money).system().generated(Gross)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("lines").identity(cls.id))

    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    with pytest.raises(AuthoringValidationError, match=r"ir\.schema\.generated_expression"):
        compile_ir(dryv.App("generation").groups(domain).stores(Database).snapshot())


def test_spatial_generation_keeps_field_ownership_and_existing_engine_rules(tmp_path: Path) -> None:
    domain = dryv.Group("spatialgeneration")
    identifier = domain.property("Id", dryv.Property.string.uuid())
    AreaValue = domain.property("Area", dryv.Property.number.double())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @domain.schema("Boundary", abstract=True)
    class Boundary(dryv.Schema):
        id = dryv.Field(identifier)
        outline = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)
        maybe_outline = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326).nullable()

    Area = domain.computation("Area", dryv.expression.area(Boundary.outline))
    Center = domain.computation("Center", dryv.expression.centroid(Boundary.outline))
    Envelope = domain.computation("Envelope", dryv.expression.envelope(Boundary.outline))
    MaybeArea = domain.computation("MaybeArea", dryv.expression.area(Boundary.maybe_outline))

    @domain.schema("Place", role=dryv.SchemaRole.ENTITY)
    class Place(Boundary):
        area = dryv.Field(AreaValue).system().generated(Area)
        maybe_area = dryv.Field(AreaValue).system().nullable().generated(MaybeArea)
        center = dryv.Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326).generated(Center)
        envelope = dryv.Field.geometry(shape=dryv.GeometryKind.ANY, srid=4326).generated(Envelope)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("places").identity(cls.id))

    actual = compile_ir(dryv.App("spatialgeneration").groups(domain).stores(Database).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "spatialgeneration")
    )


def test_spatial_source_identity_cannot_rebind_by_matching_field_names() -> None:
    domain = dryv.Group("spatialscope")
    AreaValue = domain.property("Area", dryv.Property.number.double())

    @domain.schema("Other")
    class Other(dryv.Schema):
        outline = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)

    rule = domain.computation("OtherArea", dryv.expression.area(Other.outline))

    @domain.schema("Place")
    class Place(dryv.Schema):
        outline = dryv.Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)
        area = dryv.Field(AreaValue).generated(rule).nullable().description("Wrong owner")

    with pytest.raises(dryv.AuthoringError, match="source belongs to a different schema"):
        dryv.App("spatialscope").groups(domain).snapshot()


def test_expression_context_schema_identity_is_checked_at_its_consumer() -> None:
    domain = dryv.Group("expressionowners")
    count = domain.property("Count", dryv.Property.integer())

    @domain.schema("Foreign")
    class Foreign(dryv.Schema):
        value = dryv.Field(count)

    class ForeignContext(dryv.Context):
        value = dryv.slot(Foreign)

    positive = domain.expression(
        "Positive",
        contexts=ForeignContext,
        build=lambda context: dryv.expression.greater_than(
            context.field(ForeignContext.value).field(Foreign.value), dryv.expression.value(0)
        ),
    )

    @domain.schema("Target")
    class Target(dryv.Schema):
        value = dryv.Field(count)

        @classmethod
        def invariants(cls) -> tuple[dryv.Invariant, ...]:
            return (dryv.Invariant("Positive", positive),)

    with pytest.raises(dryv.AuthoringError, match="value context belongs to a different schema"):
        dryv.App("expressionowners").groups(domain).snapshot()
