"""Every EXPECT_ERROR line must be rejected by both checkers. Never executed."""

from enum import Enum

from dryv.author import dryv
from dryv.author.app import App
from dryv.author.event import Emission
from dryv.author.event import EventValue as Event
from dryv.author.http import Http, body
from dryv.author.interaction import Collect, Present
from dryv.author.mutation import assign, increment
from dryv.author.operation import OperationValue as Operation
from dryv.author.operation import helpers as oh
from dryv.author.operation.participation import PARTICIPANT
from dryv.author.property import Member
from dryv.author.query import Arguments, QueryValue
from dryv.author.query.filter import CONTAINS
from dryv.author.read import Read
from dryv.author.schema import Field, role
from dryv.author.schema import helpers as sh
from dryv.author.schema.role import ENTITY
from dryv.author.storage import Storage
from dryv.author.theme import Dimension, Token
from dryv.author.transaction import Value
from dryv.author.transaction.isolation import SERIALIZABLE
from dryv.author.type import Type
from dryv.author.workflow import Call, FlowValue

from capability_examples.advanced import Address
from capability_examples.approval import RequestPort, Reserve
from capability_examples.interaction import Brand
from capability_examples.reporting import Search
from capability_examples.structured import Address as NestedAddress
from capability_examples.structured import AddressValue as NestedAddressValue
from collaboration.behavior import (
    Forbidden,
    MemberContext,
    MoveTask,
    MoveTaskPlan,
    TaskList,
    TaskView,
    WorkspaceCheck,
    WorkspaceMember,
)
from collaboration.models import MoveTaskInput, Task, TaskKey
from collaboration.ports import ReceiveTask, Signal
from collaboration.stores import CollaborationStores
from collaboration.values import Title, collaboration

missing = Task.nonexistent  # EXPECT_ERROR: unknown-field
dryv.field(Title).default(42)  # EXPECT_ERROR: wrong-default
dryv.field(Title).nullable().default(42)  # EXPECT_ERROR: nullable-default
dryv.field(Title).array().default(["task", 42])  # EXPECT_ERROR: array-item
dryv.http.post("/tasks").input(MoveTask.output, dryv.body())  # EXPECT_ERROR: reversed-port
Count = collaboration.property("Count", dryv.property.integer())
dryv.field(Count).find(filter=(dryv.Filter.CONTAINS,))  # EXPECT_ERROR: query-domain


def incompatible_binding(count: Value[int]) -> None:
    dryv.bind(MoveTaskInput.task_id, count)  # EXPECT_ERROR: binding-value


dryv.SchemaFacets(storage=Task.id)  # EXPECT_ERROR: wrong-facet


Signal.input.field(TaskKey.id)  # EXPECT_ERROR: absent-input
absent_schema = Signal.output.schema  # EXPECT_ERROR: absent-output
dryv.http.get("/signal").input(Signal.input, dryv.body())  # EXPECT_ERROR: absent-binding
dryv.http.post("/tasks").input(MoveTask.input)  # EXPECT_ERROR: missing-source
dryv.http.post("/tasks").output(MoveTask.output)  # EXPECT_ERROR: missing-response
MoveTask.query(WorkspaceMember)  # EXPECT_ERROR: query-kind
MoveTask.query(Forbidden)  # EXPECT_ERROR: failure-as-query
MoveTask.requires(TaskList)  # EXPECT_ERROR: policy-kind
dryv.operation(input=TaskKey, output=TaskKey).query(MoveTaskPlan)  # EXPECT_ERROR: transaction-shape
dryv.OperationFacets(http=Task.facets().storage)  # EXPECT_ERROR: operation-facet-kind


def invalid_calls(tx: dryv.Transaction[TaskKey]) -> None:
    binding = dryv.bind(TaskKey.id, tx.input.field(TaskKey.id))
    tx.call("signal", Signal, binding)  # EXPECT_ERROR: absent-call-input
    result = tx.call("consume", ReceiveTask, dryv.bind(TaskKey.id, tx.input.field(TaskKey.id)))
    result.field(TaskKey.id)  # EXPECT_ERROR: absent-call-output
    tx.require(TaskList, Forbidden)  # EXPECT_ERROR: guard-kind
    tx.evaluate("read", TaskList)  # EXPECT_ERROR: evaluation-declaration-kind


collaboration.policy("WrongContext", provides={"actor": Forbidden})  # EXPECT_ERROR: property-kind


bad_app = dryv.app("bad")
bad_app.stores(CollaborationStores, default="main")  # EXPECT_ERROR: default-store-kind
dryv.app("bad").access_store("main")  # EXPECT_ERROR: access-store-kind
dryv.storage("tasks", store="main")  # EXPECT_ERROR: storage-reference-kind
MoveTask.effects(writes=("main",))  # EXPECT_ERROR: effect-reference-kind
MoveTask.effects(transaction="participant")  # EXPECT_ERROR: participation-enum
collaboration.schema("BadRole", role="entity")  # EXPECT_ERROR: schema-role-enum
dryv.field(Title).find(filter=("equal",))  # EXPECT_ERROR: filter-enum
dryv.read(Task).select({"id": Task.id})  # EXPECT_ERROR: dictionary-selection
missing_slot = MemberContext.missing  # EXPECT_ERROR: unknown-slot
missing_result = TaskView.missing  # EXPECT_ERROR: unknown-shape-field
dryv.http("POST", "/tasks")  # EXPECT_ERROR: method-factory


def context_bindings(tx: dryv.Transaction[MoveTaskInput], number: Value[int]) -> None:
    dryv.bind(MemberContext.workspace_id, number)  # EXPECT_ERROR: context-value-type
    context = dryv.bind(WorkspaceCheck.request, tx.input)
    dryv.result(TaskKey, context)  # EXPECT_ERROR: result-binding-kind


Field(Title).default(42)  # EXPECT_ERROR: constructor-default-type
Field(Title).nullable().default(42)  # EXPECT_ERROR: constructor-nullable-type
Field(Title).array().default([42])  # EXPECT_ERROR: constructor-array-type
typed_operation = Operation(input=TaskKey, output=TaskKey)
typed_operation.query(MoveTaskPlan)  # EXPECT_ERROR: constructor-query-shape
Operation().input.field(TaskKey.id)  # EXPECT_ERROR: constructor-absent-input
input_only = Operation(input=TaskKey)
missing_output = input_only.output.schema  # EXPECT_ERROR: constructor-absent-output
output_only = Operation(output=TaskKey)
Http.post("/tasks").input(output_only.output, body())  # EXPECT_ERROR: constructor-port-direction
sh.Facets(storage=Task.id)  # EXPECT_ERROR: schema-helper-facet-type
oh.Facets(http=Task.facets().storage)  # EXPECT_ERROR: operation-helper-facet-type
App("bad").stores(CollaborationStores, default="main")  # EXPECT_ERROR: constructor-default-store
App("bad").access_store("main")  # EXPECT_ERROR: constructor-access-store-type
sh.Field(Title)  # EXPECT_ERROR: schema-helper-boundary
oh.Operation()  # EXPECT_ERROR: operation-helper-boundary


Field.project(Title)  # EXPECT_ERROR: projection-requires-source-field
Field.project(Task.parent_id).default(42)  # EXPECT_ERROR: projection-preserves-nullable-type
collaboration.schema("WrongRole", role=CONTAINS)  # EXPECT_ERROR: enum-role-domain
Field(Title).find(filter=(ENTITY,))  # EXPECT_ERROR: enum-filter-domain
MoveTask.effects(transaction=SERIALIZABLE)  # EXPECT_ERROR: enum-participation-domain
missing_role = role.MISSING  # EXPECT_ERROR: enum-member-name


def isolation_domain(value: dryv.Isolation) -> None:
    pass


isolation_domain(PARTICIPANT)  # EXPECT_ERROR: enum-isolation-domain


Storage().references("Bad", fields=(Task.id,), target=(Task,))  # EXPECT_ERROR: target-kind
Storage().references("Bad", fields=(Title,), target=(Task.id,))  # EXPECT_ERROR: source-kind


Storage().identity(Title)  # EXPECT_ERROR: identity-field-kind
Storage().same("Bad", through=Title, match=(Task.workspace_id,))  # EXPECT_ERROR: same-through-kind
Storage().same("Bad", through=Task.parent_id, match=(Title,))  # EXPECT_ERROR: same-match-kind

s = Storage()
f = Task.id
s.references("Bad", through=Title, match=(f, f))  # EXPECT_ERROR: through-kind
s.references("Bad", through=f, match=(f, Title))  # EXPECT_ERROR: match-kind
s.references("Bad", through=f, fields=(f,), target=(f,))  # EXPECT_ERROR: mixed-reference-forms

# New APIs preserve value types and declaration kinds.

assign(Task.title, increment())  # EXPECT_ERROR: assignment-value
s = Storage()
s.references("Bad", through=Title, match=(f, f))  # EXPECT_ERROR: through-property
wrong_event = Event(payload=Task)
MoveTask.emission(wrong_event, Emission.literal(1))  # EXPECT_ERROR: event-payload
MoveTask.requires(Forbidden)  # EXPECT_ERROR: policy-kind
collaboration.projection("Bad", source=Task, purpose=ENTITY)  # EXPECT_ERROR: projection-purpose

# Completion APIs keep query types, workflow directions, and theme kinds separate.


def invalid_query_values(row: QueryValue[str], args: Arguments) -> None:
    row.equal(args.field(Search.limit))  # EXPECT_ERROR: query-parameter-value
    row.literal(42)  # EXPECT_ERROR: query-literal-value


Read(Task).page(limit=Search.title, offset=Search.offset, maximum=1)  # EXPECT_ERROR: page-type
Present(MoveTask.input)  # EXPECT_ERROR: present-output-direction
Collect(MoveTask.output)  # EXPECT_ERROR: collect-input-direction


def invalid_workflow_value(value: FlowValue[str]) -> None:
    Call(Reserve).input(Reserve.input, value)  # EXPECT_ERROR: workflow-input-value


missing_workflow_port = RequestPort.missing  # EXPECT_ERROR: workflow-port-name
wrong_theme_kind: Token[Dimension] = Token.alias(Brand.white)  # EXPECT_ERROR: theme-token-kind
bad = Type.ref(Title).array().nullable().missing  # EXPECT_ERROR: type-member

bad_array: Field[list[str] | None] = Field(Title).nullable().array()  # EXPECT_ERROR: order

hook_target = MoveTask.input.field(MoveTaskInput.task_id)
bad = dryv.bind(hook_target, dryv.Change.current(Field(Count)))  # EXPECT_ERROR: hook-value
bad = dryv.bind(MoveTask.output, dryv.Change.current(Task.id))  # EXPECT_ERROR: hook-direction

Field(Title).default(None)  # EXPECT_ERROR: nonnullable-null-default

dryv.Invariant("WrongKind", WorkspaceMember)  # EXPECT_ERROR: invariant-policy-kind

dryv.field(Count).find(search=True)  # EXPECT_ERROR: numeric-search-capability

money = dryv.Property.number.money
money(minor_units=True, precision=12, scale=2)  # EXPECT_ERROR: mixed-money-units


class FirstChoice(Enum):
    YES = "yes"


class OtherChoice(Enum):
    YES = "yes"


enumeration = dryv.Property.enum
enumeration(FirstChoice, members=(Member(OtherChoice.YES),))  # EXPECT_ERROR: enum-ownership

key_input = MoveTask.input.field(MoveTaskInput.task_id)
dryv.bind(Search.limit, key_input)  # EXPECT_ERROR: read-value-type
dryv.bind(Search.title, MoveTask.output)  # EXPECT_ERROR: read-output-direction


def invalid_read_binding(tx: dryv.Transaction[MoveTaskInput]) -> None:
    context = dryv.bind(WorkspaceCheck.request, tx.input)
    MoveTask.query(TaskList, context)  # EXPECT_ERROR: read-context-kind


listed = dryv.Operation(output=Task, array=True)
Http.get("/wrong").input(listed.output, body())  # EXPECT_ERROR: array-port-direction
dryv.Operation(array=True)  # EXPECT_ERROR: absent-array-output
Call(listed).output(listed.output).field(Task.id)  # EXPECT_ERROR: array-item-field

Field.geometry(shape="point", srid=4326)  # EXPECT_ERROR: geometry-kind-enum
invalid_point: dryv.Point = {"type": "Point", "coordinates": ["bad"]}  # EXPECT_ERROR: point-value

Property = dryv.Property
Property.composite(Address, invariants=(WorkspaceMember,))  # EXPECT_ERROR: composite-rule-kind

dryv.Variant("wrong", 123)  # EXPECT_ERROR: union-value-reference
Type.union(Type.ref(Title), "raw")  # EXPECT_ERROR: union-expression-kind

Field(Title).generated(WorkspaceMember)  # EXPECT_ERROR: generation-declaration-kind

dryv.expression.area(Task.title)  # EXPECT_ERROR: spatial-operand-type
NumberCalculation = collaboration.computation("Number", dryv.expression.value(1))
Field(Title).generated(NumberCalculation)  # EXPECT_ERROR: generated-value-type


def invalid_whole_transaction(tx: dryv.Transaction[Task]) -> None:
    from collaboration.ports import ReceiveTask

    tx.call("wrong", ReceiveTask, tx.input)  # EXPECT_ERROR: whole-input-value-type
    dryv.result(TaskKey, tx.input)  # EXPECT_ERROR: whole-result-value-type


dryv.Value("raw", "scope")  # EXPECT_ERROR: raw-transaction-value
dryv.ObjectValue(Task, "raw", "scope")  # EXPECT_ERROR: raw-transaction-object
dryv.FieldBinding(Task.id, "raw")  # EXPECT_ERROR: raw-field-binding
dryv.ContextBinding(WorkspaceCheck.request, "raw")  # EXPECT_ERROR: raw-context-binding
dryv.Result(Task, ())  # EXPECT_ERROR: raw-transaction-result
dryv.FlowValue("raw")  # EXPECT_ERROR: raw-workflow-value


def invalid_nested_compensation(step: dryv.Nested) -> None:
    step.compensate(step)  # EXPECT_ERROR: compensation-declaration-kind


dryv.computed(WorkspaceMember)  # EXPECT_ERROR: computed-selection-declaration-kind


class PartialAddress(dryv.Schema):
    address = dryv.Field(NestedAddressValue).nullable()
    addresses = dryv.Field(NestedAddressValue).array()
    label = dryv.Field(Title)


class PartialContext(dryv.Context):
    request = dryv.slot(PartialAddress)


class PartialPorts(dryv.Ports):
    request = dryv.Port(PartialAddress)


def invalid_structured_paths(tx: dryv.Transaction[PartialAddress]) -> None:
    nullable = tx.input.field(PartialAddress.address)
    array = tx.input.field(PartialAddress.addresses)
    scalar = tx.input.field(PartialAddress.label)
    nullable.field(NestedAddress.city)  # EXPECT_ERROR: nullable-value-path
    array.field(NestedAddress.city)  # EXPECT_ERROR: array-value-path
    scalar.field(NestedAddress.city)  # EXPECT_ERROR: scalar-value-path
    context = dryv.Environment(PartialContext).field(PartialContext.request)
    optional_expr = context.field(PartialAddress.address)
    array_expr = context.field(PartialAddress.addresses)
    optional_expr.field(NestedAddress.city)  # EXPECT_ERROR: nullable-expression-path
    array_expr.field(NestedAddress.city)  # EXPECT_ERROR: array-expression-path
    flow = dryv.Workflow(inputs=PartialPorts).input(PartialPorts.request)
    flow.field(PartialAddress.address).field(NestedAddress.city)  # EXPECT_ERROR: nullable-flow-path
    flow.field(PartialAddress.addresses).field(NestedAddress.city)  # EXPECT_ERROR: array-flow-path


left = dryv.expression.value(1)
right = dryv.expression.value("wrong")
dryv.expression.equal(left, right)  # EXPECT_ERROR: incompatible-expression-values


dryv.Expr("raw")  # EXPECT_ERROR: raw-expression-value
dryv.ObjectExpr("raw", "context")  # EXPECT_ERROR: raw-object-expression


def invalid_construction(tx: dryv.Transaction[TaskKey]) -> None:
    key = tx.object(TaskKey, dryv.bind(TaskKey.id, tx.literal("task")))
    key.field(TaskKey.id)  # EXPECT_ERROR: constructed-value-navigation
    dryv.bind(TaskKey.id, tx.literal(1))  # EXPECT_ERROR: literal-binding-value-type
    dryv.result(Task, key)  # EXPECT_ERROR: construction-result-value-type
    tx.object(Title)  # EXPECT_ERROR: construction-declaration-kind


dryv.Construction(TaskKey, "raw", "scope")  # EXPECT_ERROR: raw-constructed-object


def invalid_object_computations() -> None:
    from capability_examples.objectcomputation import Card, Item, ItemContext, domain

    def build(context: dryv.Environment[ItemContext]) -> dryv.ObjectExpr[Item]:
        return context.field(ItemContext.record)

    compute = domain.computation
    IC = ItemContext
    text = Title
    compute("wrong", contexts=IC, output=Card, build=build)  # EXPECT_ERROR: computation-schema-type
    compute("scalar", contexts=IC, output=text, build=build)  # EXPECT_ERROR: computation-value-kind


dryv.ObjectComputation(Task, "context")  # EXPECT_ERROR: raw-object-computation
dryv.ObjectComputed(WorkspaceMember)  # EXPECT_ERROR: computed-object-declaration-kind


def invalid_join_types(join: dryv.Join, step: dryv.Step, source: dryv.FlowValue[int]) -> None:
    from capability_examples.joins import Winner

    join.bind(step, Winner.message, source)  # EXPECT_ERROR: join-value-type
    join.output(Task.title)  # EXPECT_ERROR: join-output-port-kind
    dryv.Join(mode="any")  # EXPECT_ERROR: join-mode-choice


def invalid_array_navigation(tx: dryv.Transaction[PartialAddress]) -> None:
    nullable = tx.input.field(PartialAddress.address)
    scalar = tx.input.field(PartialAddress.label)
    nullable.item(0)  # EXPECT_ERROR: nullable-array-navigation
    scalar.item(0)  # EXPECT_ERROR: scalar-array-navigation
    flow = dryv.Workflow(inputs=PartialPorts).input(PartialPorts.request)
    flow.field(PartialAddress.address).item(0)  # EXPECT_ERROR: nullable-workflow-array
    flow.field(PartialAddress.label).item(0)  # EXPECT_ERROR: scalar-workflow-array


def incompatible_query_operands(row: dryv.Row, args: dryv.Arguments) -> None:
    from capability_examples.querymatrix import Item, Search

    row.field(Item.score).equal(args.field(Search.title))  # EXPECT_ERROR: nullable-query-type
    score, title = row.field(Item.score), args.field(Search.title)
    score.compare("equal", title)  # EXPECT_ERROR: query-comparison-type
    row.field(Item.state).literal("open")  # EXPECT_ERROR: query-enum-literal-type


dryv.QueryValue("raw", "scope")  # EXPECT_ERROR: raw-query-value
dryv.Argument(Search.title, "scope")  # EXPECT_ERROR: raw-query-argument
dryv.Predicate("raw", "scope")  # EXPECT_ERROR: raw-query-predicate
dryv.Order("raw", "scope")  # EXPECT_ERROR: raw-query-order
collaboration.application("raw", Task)  # EXPECT_ERROR: application-declaration-kind
WorkspaceMember.role("authorization")  # EXPECT_ERROR: policy-role-enum
collaboration.policy("WrongRule", rule=TaskList)  # EXPECT_ERROR: policy-rule-declaration-kind


def incompatible_field_filter_types() -> None:
    from dryv.author.query import filter

    from capability_examples.fieldfilters import Count, Flag, State

    dryv.Field(State).find(filter=(filter.CONTAINS,))  # EXPECT_ERROR: enum-text-filter
    values = dryv.Field(Count).array()
    values.find(filter=(filter.PREFIX,))  # EXPECT_ERROR: numeric-array-text-filter
    dryv.Field(Flag).find(filter=(filter.GREATER_THAN,))  # EXPECT_ERROR: boolean-number-filter
    dryv.Field(Title).find(filter=("equal",))  # EXPECT_ERROR: filter-enum-required


def temporal_property_rules() -> None:
    dryv.Property.temporal.offset(days=0.5)  # EXPECT_ERROR: calendar components are integers
    dryv.Property.temporal.offset(seconds="one")  # EXPECT_ERROR: seconds must be numeric
    dryv.Property.temporal.instant().past(False)  # EXPECT_ERROR: omission differs from False
    dryv.Property.temporal.date().between(min=Title)  # EXPECT_ERROR: a bound is not a property


def field_source_contract_types() -> None:
    from capability_examples.fieldcontracts import Fill, FillInput, FindUser, User

    source = dryv.Source.value(Fill.output)
    current = dryv.Source.current()
    port = Fill.input.field(FillInput.value)
    dryv.Source.value(Fill.input)  # EXPECT_ERROR: a source requires an output port
    source.input(Fill.output, current)  # EXPECT_ERROR: binding target must be an input field
    source.input(port, User.pair)  # EXPECT_ERROR: a list of numbers is not text
    dryv.Field(Title).sources(fill=Fill)  # EXPECT_ERROR: operation is not a Source declaration
    dryv.Field(Title).sources(fill=lambda: Fill)  # EXPECT_ERROR: deferred source must return Source
    dryv.Field(Title).related(via=Fill.input)  # EXPECT_ERROR: navigation uses field handles
    dryv.Field(Title).defer(FindUser, reason="Pending")  # EXPECT_ERROR: unresolved identity is text
    dryv.Field(Title).related(via=User.id, cardinality="unknown")  # EXPECT_ERROR: closed vocabulary


def default_calculation_type_must_match_field_value() -> None:
    from capability_examples.fieldcontracts import Count, DefaultTitle, Text

    dryv.Field(Count).default(DefaultTitle)  # EXPECT_ERROR: text calculation is not a number
    dryv.Field(Text).default({"name": "Ada"})  # EXPECT_ERROR: text default cannot be an object


def field_selection_uses_typed_vocabulary() -> None:
    dryv.Field(Title).find(select="never")  # EXPECT_ERROR: use a Selection member


def projection_helpers_do_not_expose_raw_state_or_inferred_members() -> None:
    from dryv.author.schema import helpers as sh

    from capability_examples.schemacontracts import NamesResult, Picked, User

    sh.Array(min="one")  # EXPECT_ERROR: length is an integer
    _ = Picked.title  # EXPECT_ERROR: builder projection has no inferred attributes
    _ = NamesResult.title  # EXPECT_ERROR: query-derived fields are not inferred
    dryv.Projection(User).usage(User.title, array=True)  # EXPECT_ERROR: use authored Array config
    dryv.Field(Picked).default(7)  # EXPECT_ERROR: opaque schema default requires an object


def query_selection_uses_typed_result_members() -> None:
    from capability_examples.schemacontracts import Contacts, records

    records.schema("Bad", query=Contacts, selection=("owner",))  # EXPECT_ERROR: typed path


def storage_requires_read_handles_and_typed_index_options() -> None:
    from capability_examples.storagecontracts import Document, Titles

    dryv.Storage.View("Bad", query=Document)  # EXPECT_ERROR: registered read required
    dryv.Storage.View("Bad", query=Titles, lifecycle="runtime")  # EXPECT_ERROR: lifecycle
    dryv.Storage("docs").index(Document.title, text_search=42)  # EXPECT_ERROR: language name


def storage_layouts_and_hooks_use_owned_typed_handles() -> None:
    from capability_examples.storagevariants import Count, Node, Notice, Notify

    dryv.Partitioning(strategy="modulo", keys=(Node.id,))  # EXPECT_ERROR: strategy
    dryv.Partitioning(strategy="hash", keys=("id",))  # EXPECT_ERROR: field handle
    dryv.Bound.hash("two", 0)  # EXPECT_ERROR: integer modulus
    dryv.Series("2026", "2027", "week", "p")  # EXPECT_ERROR: series unit
    dryv.bind(Notify.input.field(Notice.id), dryv.Change.current(Count))  # EXPECT_ERROR: field
    dryv.Storage("nodes").index(Node.id, method="spgist")  # EXPECT_ERROR: index method


def temporal_expressions_preserve_value_types_and_declaration_kinds() -> None:
    from capability_examples.expressionmatrix import Authenticated, Request

    dryv.expression.date(dryv.expression.value(1))  # EXPECT_ERROR: temporal string value
    dryv.expression.in_time_zone(dryv.expression.now(), 3)  # EXPECT_ERROR: zone name
    dryv.expression.duration(days="one")  # EXPECT_ERROR: integer units
    dryv.expression.duration(weeks=1)  # EXPECT_ERROR: unsupported duration unit
    dryv.expression.reference(Authenticated)  # EXPECT_ERROR: policy is not an expression
    dryv.expression.reference(Request)  # EXPECT_ERROR: schema is not an expression
    one = dryv.expression.value(1)
    text = dryv.expression.value("x")
    dryv.expression.add(one, one, text)  # EXPECT_ERROR: numeric operand


def expression_literal_shapes_remain_explicit() -> None:
    from capability_examples.expressionmatrix import Request

    dryv.expression.value(Request)  # EXPECT_ERROR: schema declaration is not literal data
    dryv.expression.value(object())  # EXPECT_ERROR: unsupported literal
    dryv.expression.value({1: "value"})  # EXPECT_ERROR: object keys are strings


def invalidation_targets_must_be_operations() -> None:
    from capability_examples.operationmatrix import Invalid, Write

    Write.invalidates(Invalid)  # EXPECT_ERROR: failure is not an operation


def heterogeneous_event_declarations_do_not_relax_payload_bindings() -> None:
    from capability_examples.operationmatrix import Changed, Write

    Write.emission(Changed, dryv.Emission.literal(42))  # EXPECT_ERROR: schema payload required


def prefix_predicates_require_string_values(
    value: dryv.QueryValue[int], argument: dryv.Argument[int]
) -> None:
    value.compare("prefix", argument)  # EXPECT_ERROR: numeric prefix is not supported


def read_envelopes_require_structured_outputs_and_integer_metadata() -> None:
    from capability_examples.readenvelope import List, Page, Record, Rows

    dryv.Read.Envelope(total=Record.title)  # EXPECT_ERROR: integer metadata field
    dryv.Read.Envelope(rows=Record.title)  # EXPECT_ERROR: structured row field
    no_output = dryv.Operation()
    envelope = dryv.Read.Envelope(rows=Page.items)
    no_output.query(Rows, envelope=envelope)  # EXPECT_ERROR: schema output required
    List.query(Rows, envelope={"items": "rows"})  # EXPECT_ERROR: authored envelope contract


def direct_mutation_input_handles_do_not_claim_deeper_paths() -> None:
    from capability_examples.inputpathlimit import Address, Probe, Request

    address = Probe.input.field(Request.address)
    address.field(Address.city)  # EXPECT_ERROR: InputField metadata is not a nested selector


def transaction_roots_require_schema_contracts() -> None:
    from capability_examples.transactionmatrix import Count, Request, domain, identity

    domain.transaction(
        "BadScalar",
        input=Request,
        output=Count,  # EXPECT_ERROR: transaction result requires a schema
        steps=identity,
    )
    g = domain
    r = Request
    fn = identity
    g.transaction("NoInput", output=r, steps=fn)  # EXPECT_ERROR: input schema required
    g.transaction("NoOutput", input=r, steps=fn)  # EXPECT_ERROR: output schema required


def required_mutation_fields_still_reject_null() -> None:
    from capability_examples.mutationmatrix import Record

    dryv.assign(Record.title, dryv.literal_assignment(None))  # EXPECT_ERROR: non-null target


def scope_facet_kinds_remain_distinct() -> None:
    dryv.App("bad_scope").facets(dryv.GroupFacets())  # EXPECT_ERROR: app-facet-kind
    dryv.Group("bad_scope").facets(dryv.AppFacets())  # EXPECT_ERROR: group-facet-kind
    dryv.HttpScope(10)  # EXPECT_ERROR: scope-root-value


def workflow_correlation_paths_and_listener_kinds_remain_typed() -> None:
    from capability_examples.workflowmatrix import Await, Details, Inputs, Message, wait

    prefix = wait.payload().field(Message.details)
    request = Await.input(Inputs.request)
    key = request.field(Message.details).field(Details.key)
    wait.match(Details.key, request, within=prefix)  # EXPECT_ERROR: correlation-value-type
    wait.match(Details.key, key, within=key)  # EXPECT_ERROR: correlation-prefix-type
    dryv.Operation().on(dryv.View())  # EXPECT_ERROR: listener-declaration-kind


def interaction_paths_preserve_binding_types_and_reject_unchecked_strings() -> None:
    from capability_examples.interactionmatrix import Context, Detail, Details, Message, Update

    collect = dryv.Collect(Update.input)
    wrong_value = Detail.context(Context.message)
    prefix = (Message.details,)
    collect.bind(Details.key, wrong_value, within=prefix)  # EXPECT_ERROR: nested-bind
    collect.select("details.title")  # EXPECT_ERROR: string-path
    bad_path = (Message.details, "title")
    dryv.Present(Update.output).select(bad_path)  # EXPECT_ERROR: string-field


def relation_choices_reject_unrecognized_vocabulary() -> None:
    from capability_examples.relationmatrix import Links, Target

    dryv.relation(Links.one, Target.id, cardinality="several")  # EXPECT_ERROR: relation-cardinality
    dryv.relation(Links.one, Target.id, on_delete="remove")  # EXPECT_ERROR: relation-lifecycle


# Authentication defaults only accept explicit booleans.
def authentication_defaults() -> None:
    dryv.App("app").authenticated("true")  # EXPECT_ERROR: authentication-app-bool
    dryv.Group("group").authenticated(None)  # EXPECT_ERROR: authentication-group-bool
    dryv.Operation().authenticated(1)  # EXPECT_ERROR: authentication-operation-bool


def property_family_types() -> None:
    from capability_examples.propertyfamilies import Count, Name

    dryv.Property.integer().derive().length(min=1)  # EXPECT_ERROR: numeric-length
    dryv.Property.string().derive().range(min=1)  # EXPECT_ERROR: string-range
    dryv.Property.integer().normalize(dryv.Normalize.trim())  # EXPECT_ERROR: numeric-normalization
    dryv.Field(Name).default(1)  # EXPECT_ERROR: family-field-value
    dryv.Field(Name.allowEmpty).default(False)  # EXPECT_ERROR: variant-field-value
    dryv.Field(Count.positive).default("one")  # EXPECT_ERROR: numeric-variant-value

    class Wrong(dryv.Property[int]):
        base = dryv.Property.string()  # EXPECT_ERROR: family-base-value-type

    dryv.Field(Wrong)


def property_builder_domains_remain_specific_after_derivation() -> None:
    dryv.Property.string().derive().precision("second")  # EXPECT_ERROR: string-temporal-method
    dryv.Property.temporal.date().derive().length(min=1)  # EXPECT_ERROR: temporal-string-method
    dryv.Property.boolean().derive().ordered()  # EXPECT_ERROR: boolean-enum-method


enum_group = dryv.Group("enum_typing")


@enum_group.property("DecoratedStatus", dryv.Property.enum)
class DecoratedStatus(Enum):
    pending = "pending"


@enum_group.property("OtherStatus", dryv.Property.enum)
class OtherStatus(Enum):
    pending = "pending"


dryv.Field(DecoratedStatus).default("pending")  # EXPECT_ERROR: enum values require their enum class
dryv.Field(DecoratedStatus).default(OtherStatus.pending)  # EXPECT_ERROR: different enum value
enum_group.property("Invalid", dryv.Property.string)  # EXPECT_ERROR: unsupported class builder
enum_group.property("Invalid", dryv.Property.enum)(str)  # EXPECT_ERROR: not an Enum subclass
