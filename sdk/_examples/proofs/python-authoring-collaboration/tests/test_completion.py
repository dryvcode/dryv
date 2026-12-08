"""Independent evidence for advanced values, full query contracts and orchestration."""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import dryv.author as current
import pytest
from dryv.author.properties import CompositeProperty
from dryv.author.properties import TypeParameter as OfficialParameter
from dryv.compiler.mapping import compile_ir
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from authoring_preview import dryv
from authoring_preview.query import Argument, Parameter, Parameters, QueryValue
from authoring_preview.read import Read
from authoring_preview.theme import Color, Mode, Theme, Token, Tokens
from authoring_preview.workflow import Call, Port, Ports, Workflow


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

    official = current.dryv.group("advanced")
    values = official.properties(
        {"Text": current.prop.string(), "Count": current.prop.number.uint16()}
    )
    official.properties(
        {
            "Address": current.prop.composite(
                {
                    "street": current.field(values.Text),
                    "number": current.field(values.Count).optional(),
                }
            ),
            "Labels": current.prop.record(values.Text, values.Count),
            "Pair": current.prop.tuple(values.Text, values.Count),
            "Created": current.prop.temporal.instant().precision("millisecond").past(),
        }
    )
    expected = compile_ir(current.dryv.app("advanced").groups(official).snapshot())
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

    official = current.dryv.group("reporting")
    values = official.properties(
        {"Text": current.prop.string(), "Count": current.prop.number.integer()}
    )
    models = official.schemas(
        {
            "Item": current.schema({"name": current.field(values.Text)})
            .role("entity")
            .facets(storage=current.storage("items").primary_key("name"))
        }
    )
    query = current.read_query(models.Item).params(
        {"name": values.Text, "limit": values.Count, "offset": values.Count}
    )
    query.where(lambda row, args: (row.column(models.Item.field("name")).eq(args["name"]),))
    query.select(lambda row: {"name": row.column(models.Item.field("name"))})
    query.order_by(lambda row: (row.column(models.Item.field("name")).order("asc"),))
    query.page(limit="limit", offset="offset", max_limit=100)
    official.queries({"Items": query})
    official.facets(storage_store="main")
    expected = compile_ir(
        current.dryv.app("reporting").groups(official).stores({"main": current.store()}).snapshot()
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
    with pytest.raises(current.AuthoringError, match="different declaration"):
        read.where(lambda row, args: (row.field(Item.name).equal(args.field(Other.name)),))
    symbols: list[tuple[QueryValue[str], Argument[str]]] = []

    def remember(row: dryv.Row, args: dryv.Arguments) -> tuple[dryv.Predicate, ...]:
        symbols.append((row.field(Item.name), args.field(Search.name)))
        return ()

    read.where(remember)
    with pytest.raises(current.AuthoringError, match="escaped"):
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

    official = current.dryv.group("flow")
    values = official.properties({"Text": current.prop.string()})
    models = official.schemas({"Message": current.schema({"text": current.field(values.Text)})})
    operations = official.operations(
        {"Echo": current.operation().inputs(models.Message).outputs(models.Message)}
    )
    workflow = current.workflow().inputs(message=models.Message).outputs(message=models.Message)
    step = current.operation_step(operations.Echo).input(0, workflow.input(0))
    workflow.steps({"echo": step}).start("echo").bind_output(0, step.output(0))
    official.workflows({"EchoFlow": workflow})
    expected = compile_ir(
        current.dryv.app("flow").groups(official).provides(operations.Echo).snapshot()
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
    official = current.dryv.group("theme")
    official.themes(
        {
            "Brand": current.theme(
                {
                    "white": current.token.color("#ffffff"),
                    "black": current.token.color("#000000"),
                    "background": current.token.alias("color", "white"),
                    "spacing": current.token.dimension(8),
                },
                {"surface.background": "background"},
                {"dark": current.theme_mode({"surface.background": "black"}, color_scheme="dark")},
            )
        }
    )
    expected = compile_ir(current.dryv.app("theme").groups(official).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(typescript_example(tmp_path, "theme"))


def test_theme_rejects_alias_cycles_and_foreign_collections() -> None:
    class Cycle(Tokens):
        first: Token[Color] = Token.alias(lambda: Cycle.second)
        second: Token[Color] = Token.alias(lambda: Cycle.first)

    group = dryv.Group("cycle")
    group.theme("Cycle", Theme(Cycle, roles={}))
    with pytest.raises(current.AuthoringError, match="alias cycle"):
        dryv.App("cycle").groups(group).snapshot()

    class Other(Tokens):
        black = Token.color("black")

    class Local(Tokens):
        black = Token.alias(Other.black)

    local = dryv.Group("foreign_tokens")
    local.theme("Local", Theme(Local, roles={}))
    with pytest.raises(current.AuthoringError, match="not in this collection"):
        dryv.App("foreign_tokens").groups(local).snapshot()


@pytest.mark.parametrize("name", ["advanced", "reporting", "approval", "interaction"])
def test_capability_examples_compile_through_real_subprocess(name: str) -> None:
    import sys
    from pathlib import Path

    from dryv.compiler.execution.project import capture_author_entrypoint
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
    with pytest.raises(current.AuthoringError, match="local start"):
        app.snapshot()
    correct = Call(endpoint)
    local.step("correct", correct).start(correct)
    first = compile_ir(app.snapshot())
    assert semantic_ir_digest(first) == semantic_ir_digest(compile_ir(app.snapshot()))
    with pytest.raises(current.AuthoringError, match="reused"):
        Workflow().step("reuse", correct)


def test_cross_workflow_values_fail_even_with_identical_port_declarations() -> None:
    from capability_examples.approval import RequestPort, Reserve

    group = dryv.Group("foreignflow")
    first = Workflow(inputs=RequestPort)
    second = Workflow(inputs=RequestPort)
    call = Call(Reserve).input(Reserve.input, first.input(RequestPort.request))
    second.step("call", call).start(call)
    group.workflow("Second", second)
    with pytest.raises(current.AuthoringError, match="another workflow"):
        dryv.App("foreignflow").groups(group).snapshot()


def test_interaction_contexts_are_typed_and_owned_by_one_view() -> None:
    from authoring_preview.interaction import Invoke, View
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
    with pytest.raises(current.AuthoringError, match="another view"):
        dryv.App("viewcontext").groups(group).snapshot()
    with pytest.raises(current.AuthoringError, match="reused"):
        first.part("reuse", wrong)


def test_generic_arity_and_unbound_parameters_are_author_errors() -> None:
    from authoring_preview.type import Parameter, Type

    group = dryv.Group("generic")
    text = group.property("Text", dryv.Property.string())
    item = Parameter("T")
    other = Parameter("Other")
    with pytest.raises(current.AuthoringError, match="undeclared"):
        group.generic("Bad", parameters=(item,), body=Type.parameter(other).array())
    generic = group.generic(
        "List", parameters=(item,), body=Type.object({"items": Type.parameter(item).array()})
    )
    with pytest.raises(current.AuthoringError, match="every parameter"):
        generic.apply()
    with pytest.raises(current.AuthoringError, match="every parameter"):
        generic.apply(Type.parameter(item))
    group.property("TextList", generic.apply(Type.ref(text)))
    actual = compile_ir(dryv.App("generic").groups(group).snapshot())
    official = current.dryv.group("generic")
    values = official.properties({"Text": current.prop.string()})

    # The official callback defines T; field arrays in the generic body encode the same type.
    def page(parameter: OfficialParameter) -> CompositeProperty:
        return current.prop.composite({"items": current.field(parameter).array()})

    definition = current.prop.generic.define(page)
    registered = official.properties({"List": definition})
    official.properties({"TextList": current.prop.generic.apply(registered.List, (values.Text,))})
    expected = compile_ir(current.dryv.app("generic").groups(official).snapshot())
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
    with pytest.raises(current.AuthoringError, match="dedicated"):
        Call(Reserve).compensate(compensate)
    with pytest.raises(current.AuthoringError, match="compensation"):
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
    official = current.dryv.group("paths")
    values = official.properties({"Text": current.prop.string()})
    details = official.schemas({"Details": current.schema({"title": current.field(values.Text)})})
    envelope = official.schemas(
        {"Envelope": current.schema({"details": current.field(details.Details)})}
    )
    operations = official.operations(
        {"Echo": current.operation().inputs(title=values.Text).outputs(values.Text)}
    )
    workflow = current.workflow().inputs(envelope=envelope.Envelope).outputs(title=values.Text)
    call = current.operation_step(operations.Echo).input(
        0, workflow.input(0).at("details", "title")
    )
    workflow.steps({"echo": call}).start("echo").bind_output(0, call.output(0))
    official.workflows({"Echo": workflow})
    expected = compile_ir(
        current.dryv.app("paths").groups(official).provides(operations.Echo).snapshot()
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

    official = current.dryv.group("owned")
    owner = official.feature("Catalog")
    values = owner.properties({"Text": current.prop.string()})
    models = owner.schemas({"Message": current.schema({"title": current.field(values.Text)})})
    expressions = owner.expressions({"Allowed": current.value(True)})
    owner.policies({"Policy": current.policy().rule(expressions.Allowed)})
    owner.failures(
        {
            "Rejected": current.failure("REJECTED")
            .payload(models.Message)
            .description("Rejected request")
        }
    )
    owner.events({"Changed": current.event().payload(models.Message)})
    operations = owner.operations(
        {
            "Echo": current.operation().inputs(models.Message).outputs(models.Message),
            "Ping": current.operation(),
        }
    )
    workflow = (
        current.workflow().steps({"ping": current.operation_step(operations.Ping)}).start("ping")
    )
    owner.workflows({"Flow": workflow})
    expected = compile_ir(
        current.dryv.app("owned")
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
    official = current.dryv.group("hooks").facets(storage_store="main")
    values = official.properties({"Text": current.prop.string()})
    operations = official.operations({"Notify": current.operation().inputs(id=values.Text)})
    official.schemas(
        {
            "Record": current.schema({"id": current.field(values.Text)})
            .role("entity")
            .facets(
                storage=current.storage("records")
                .primary_key("id")
                .hook(
                    "NotifyCreated",
                    event="insert",
                    timing="after-commit",
                    coverage="managed-writes",
                    operation=operations.Notify,
                    inputs={"id": current.change_binding("current", "id")},
                )
            )
        }
    )
    expected = compile_ir(
        current.dryv.app("hooks")
        .groups(official)
        .stores({"main": current.store()})
        .provides(operations.Notify)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert Record.id.owner is Record
    other = group.operation("Other", dryv.Operation(input=NotifyInput))
    binding = dryv.bind(other.input.field(NotifyInput.id), dryv.Change.current(Record.id))
    with pytest.raises(current.AuthoringError, match="another operation"):
        dryv.Storage("records").hook(
            "Wrong",
            notify,
            binding,
            event="insert",
            timing="after-commit",
            coverage="managed-writes",
        )
    with pytest.raises(current.AuthoringError, match="unavailable"):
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
    official = current.dryv.group("scalarflow").facets(storage_store="main")
    values = official.properties({"Text": current.prop.string()})
    schemas = official.schemas({"Key": current.schema({"id": current.field(values.Text)})})
    operations = official.operations(
        {
            "Provide": current.operation()
            .outputs(values.Text)
            .effects(reads=("main",), transaction="participant")
        }
    )

    from dryv.author.transactions import TransactionBuilder

    def build(tx: TransactionBuilder) -> object:
        return {"id": tx.call("get", operations.Provide, {})}

    official.queries(
        {
            "Plan": current.transaction_query(store="main")
            .input(schemas.Key)
            .output(schemas.Key)
            .steps(build)
        }
    )
    expected = compile_ir(
        current.dryv.app("scalarflow")
        .groups(official)
        .stores({"main": current.store()})
        .provides(operations.Provide)
        .snapshot()
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_composites_reject_schema_only_semantics_instead_of_dropping_them() -> None:
    group = dryv.Group("composite_semantics")
    text = group.property("Text", dryv.Property.string())

    class WithDefault(dryv.Composite):
        title = dryv.Field(text).default("hidden")

    with pytest.raises(current.AuthoringError, match="composite"):
        dryv.Property.composite(WithDefault)

    class WithStorage(dryv.Composite):
        title = dryv.Field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("wrong"))

    with pytest.raises(current.AuthoringError, match="composite"):
        dryv.Property.composite(WithStorage)


def test_explicit_null_defaults_are_diagnosed_before_snapshot_information_loss() -> None:
    group = dryv.Group("null_defaults")
    text = group.property("Text", dryv.Property.string())
    with pytest.raises(current.AuthoringError, match="null default"):
        dryv.Field(text).nullable().default(None)
