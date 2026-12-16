"""Consumer typing assertions, checked by both mypy and Pyright."""

from enum import Enum
from typing import assert_type

from dryv.author import dryv
from dryv.author.app import App
from dryv.author.http import Http, ResponseHandle, body, respond, status
from dryv.author.http.status import OK
from dryv.author.operation import (
    InputField,
    InputPort,
    OutputPort,
    participation,
)
from dryv.author.operation import (
    OperationValue as Operation,
)
from dryv.author.operation import helpers as oh
from dryv.author.operation.participation import PARTICIPANT
from dryv.author.property import Member
from dryv.author.query import Argument, Arguments, QueryValue, filter
from dryv.author.query.filter import CONTAINS, EQUAL
from dryv.author.schema import Field, role
from dryv.author.schema import helpers as sh
from dryv.author.schema.role import ENTITY
from dryv.author.storage import Storage
from dryv.author.theme import Color, Token
from dryv.author.transaction import ObjectValue, Value, isolation
from dryv.author.transaction.isolation import SERIALIZABLE
from dryv.author.type import Type
from dryv.author.workflow import Call, FlowValue

from capability_examples.approval import Approval, Request, RequestPort, Reserve
from capability_examples.interaction import Brand
from capability_examples.reporting import Search
from capability_examples.structured import (
    Account as StructuredAccount,
)
from capability_examples.structured import (
    Address as StructuredAddress,
)
from capability_examples.structured import (
    AddressOf as StructuredAddressOf,
)
from capability_examples.structured import (
    Check as StructuredCheck,
)
from capability_examples.structured import (
    Country as StructuredCountry,
)
from capability_examples.structured import (
    Lookup as StructuredLookup,
)
from capability_examples.structured import (
    Request as StructuredRequest,
)
from collaboration.behavior import (
    AssigneeView,
    MemberContext,
    MoveTask,
    TaskView,
    WorkspaceCheck,
    WorkspaceMember,
)
from collaboration.models import MoveTaskInput, Task, TaskKey
from collaboration.ports import ProvideTaskKey, ReceiveTask, Signal
from collaboration.stores import CollaborationStores
from collaboration.task_base import TaskBase
from collaboration.values import Title, collaboration
from collaboration.workspace_task import WorkspaceTask

assert_type(Task.title, dryv.Field[str])
assert_type(Task.parent_id, dryv.Field[str | None])
assert_type(dryv.field(Title).optional().array().nullable(), dryv.Field[list[str] | None])
assert_type(MoveTask.input.field(MoveTaskInput.task_id), InputField[str])
assert_type(dryv.field(Title).default("A task"), dryv.Field[str])

assert_type(Task.facets(), dryv.SchemaFacets)
assert_type(Task.relations(), tuple[dryv.Relation, ...])


assert_type(Task.id, dryv.Field[str])
assert_type(TaskBase.id, dryv.Field[str])
assert_type(Signal.input, None)
assert_type(Signal.output, None)
assert_type(ReceiveTask.input, InputPort[TaskKey])
assert_type(ReceiveTask.output, None)
assert_type(ProvideTaskKey.input, None)
assert_type(ProvideTaskKey.output, OutputPort[TaskKey])
assert_type(MoveTask.input.field(MoveTaskInput.task_id), InputField[str])


def absent_calls(tx: dryv.Transaction[TaskKey]) -> None:
    tx.call("signal", Signal)
    assert_type(
        tx.call("consume", ReceiveTask, dryv.bind(TaskKey.id, tx.input.field(TaskKey.id))), None
    )
    assert_type(tx.call("produce", ProvideTaskKey), ObjectValue[TaskKey])


assert_type(MoveTaskInput.new_parent_id, dryv.Field[str | None])


assert_type(CollaborationStores.main, dryv.Store)
assert_type(MemberContext.workspace_id, dryv.ScalarSlot[str])
assert_type(WorkspaceCheck.request, dryv.ObjectSlot[MoveTaskInput])
assert_type(
    dryv.Environment(WorkspaceCheck).field(WorkspaceCheck.request), dryv.ObjectExpr[MoveTaskInput]
)
assert_type(TaskView.id, dryv.Column[str])
assert_type(TaskView.assignee, dryv.Related[AssigneeView])


def typed_context(tx: dryv.Transaction[MoveTaskInput]) -> None:
    assert_type(tx.policy(WorkspaceMember, MemberContext.workspace_id), dryv.Value[str])
    assert_type(dryv.bind(WorkspaceCheck.request, tx.input), dryv.ContextBinding)
    assert_type(
        dryv.bind(MoveTaskInput.task_id, tx.input.field(MoveTaskInput.task_id)), dryv.FieldBinding
    )


# Both import styles resolve the same classes and preserve generic constructor inference.
assert_type(Field(Title), dryv.Field[str])
assert_type(Field(Title).array().nullable(), dryv.Field[list[str] | None])
assert_type(Field(Title).optional().default("task"), dryv.Field[str])
assert_type(Operation(), dryv.Operation[None, None])
assert_type(Operation(input=TaskKey), dryv.Operation[InputPort[TaskKey], None])
assert_type(Operation(output=TaskKey), dryv.Operation[None, OutputPort[TaskKey]])
assert_type(
    Operation(input=MoveTaskInput, output=TaskKey),
    dryv.Operation[InputPort[MoveTaskInput], OutputPort[TaskKey]],
)
assert_type(sh.Facets(), dryv.SchemaFacets)
assert_type(oh.Facets(), dryv.OperationFacets)
assert_type(Http.post("/tasks").input(MoveTask.input, body()), Http)
assert_type(respond(Http.Status.OK), ResponseHandle)
assert_type(App("typed"), App)

assert_type(sh.project_field(Task.id), dryv.Field[str])


assert_type(Field.project(Task.id), dryv.Field[str])
assert_type(Field.project(Task.parent_id), dryv.Field[str | None])
assert_type(Field(Title).find(filter=(EQUAL, CONTAINS)), dryv.Field[str])
assert_type(Field(Title).find(filter=(filter.PREFIX,)), dryv.Field[str])
assert_type(respond(OK), ResponseHandle)
assert_type(respond(status.OK), ResponseHandle)


def accepts_role(value: dryv.SchemaRole) -> None:
    pass


def accepts_participation(value: dryv.Participation) -> None:
    pass


def accepts_isolation(value: dryv.Isolation) -> None:
    pass


accepts_role(ENTITY)
accepts_role(role.ENTITY)
accepts_participation(PARTICIPANT)
accepts_participation(participation.FORBIDDEN)
accepts_isolation(SERIALIZABLE)
accepts_isolation(isolation.READ_COMMITTED)


assert_type(Task.id, dryv.Field[str])
assert_type(WorkspaceTask.id, dryv.Field[str])
assert_type(Task.workspace_id, dryv.Field[str])
assert_type(Storage("tasks").identity(Task.id), Storage)
assert_type(
    Storage("tasks").same("ParentWorkspace", through=Task.parent_id, match=(Task.workspace_id,)),
    Storage,
)

assert_type(dryv.Operation(output=Title), dryv.Operation[None, dryv.ValueOutput[str]])
assert_type(dryv.operation(output=Title), dryv.Operation[None, dryv.ValueOutput[str]])


assert_type(Type.ref(Title).nullable().array(), Type[list[str | None]])
assert_type(Token.alias(Brand.white), Token[Color])
assert_type(Approval.input(RequestPort.request), FlowValue[Request])
assert_type(Approval.input(RequestPort.request).field(Request.id), FlowValue[str])
assert_type(Call(Reserve).output(Reserve.output), FlowValue[Request])


def typed_query_values(row: QueryValue[str], args: Arguments) -> None:
    assert_type(args.field(Search.title), Argument[str])
    assert_type(row.equal(args.field(Search.title)), dryv.Predicate)


assert_type(Field(Title).array().nullable(), dryv.Field[list[str] | None])
assert_type(Field(Title).array().nullable(), dryv.Field[list[str] | None])

assert_type(
    dryv.bind(MoveTask.input.field(MoveTaskInput.task_id), dryv.Change.current(Task.id)),
    dryv.HookBinding,
)


def scalar_transaction_result(tx: dryv.Transaction[MoveTaskInput]) -> None:
    assert_type(tx.call("value", Operation(output=Title)), dryv.Value[str])


assert_type(Field(Title).nullable().default(None), Field[str | None])
assert_type(Field(Title).array(min=1, max=5), Field[list[str]])
assert_type(
    collaboration.property("SingleTyping", dryv.Property.tuple(Title)), dryv.Property[tuple[str]]
)
assert_type(
    collaboration.property("PairTyping", dryv.Property.tuple(Title, Title)),
    dryv.Property[tuple[str, str]],
)

# Schema value requirements accept boolean expression handles.
InvariantRule = collaboration.expression("InvariantRule", dryv.expression.value(True))
assert_type(dryv.Invariant("Allowed", InvariantRule), dryv.Invariant)

assert_type(Field(Title).find(filter=filter.ALL, sort=True, search=True), Field[str])
assert_type(Field(Title).nullable().find(filter=filter.ALL), Field[str | None])

Price = collaboration.property(
    "Price", dryv.Property.number.money(currency="KES", precision=18, scale=2)
)
Cents = collaboration.property(
    "Cents", dryv.Property.number.money(currency="KES", minor_units=True)
)
assert_type(Price, dryv.Property[float])
assert_type(Cents, dryv.Property[int])


class Publication(Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


PublicationState = collaboration.property(
    "PublicationState",
    dryv.Property.enum(Publication, members=(Member(Publication.DRAFT, title="Draft"),)),
)
assert_type(PublicationState, dryv.Property[Publication])
assert_type(Field(PublicationState).default(Publication.DRAFT), Field[Publication])

assert_type(WorkspaceMember.field(MemberContext.workspace_id), dryv.PolicyValue[str])
assert_type(
    dryv.bind(Search.title, MoveTask.input.field(MoveTaskInput.task_id)), dryv.ParameterBinding
)

Listed = dryv.Operation(output=Task, array=True)
assert_type(Listed.output, dryv.ArrayOutput[Task])
assert_type(dryv.Operation(output=Task, array=False).output, OutputPort[Task])
assert_type(dryv.Emission.output(Listed.output), dryv.EmissionValue[list[Task]])
assert_type(Call(Listed).output(Listed.output), FlowValue[list[Task]])
assert_type(dryv.Operation(output=Title, array=True).output, dryv.ArrayOutput[str])


def array_results(tx: dryv.Transaction[TaskKey]) -> None:
    assert_type(tx.call("list", Listed), Value[list[Task]])


Position: dryv.Point = {"type": "Point", "coordinates": [36.8, -1.3]}
assert_type(
    Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326).default(Position),
    Field[dryv.GeometryValue],
)
assert_type(Field.unknown(), Field[object])
assert_type(Field.dynamic(), Field[object])

assert_type(Field.dynamic().array(), Field[list[object]])
assert_type(Field.unknown().array().nullable(), Field[list[object] | None])

Score = collaboration.property("Score", dryv.Property.integer().format("score"))
assert_type(Score, dryv.Property[int])

assert_type(Type.union(Type.ref(Title), Type.literal(1)), Type[str | int])
assert_type(dryv.Variant("task", Task), dryv.Variant[Task])
assert_type(dryv.Variant("title", Title), dryv.Variant[str])


@collaboration.schema("GeometryBase", abstract=True)
class GeometryBase(dryv.Schema):
    outline = Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)
    maybe = Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326).nullable()


GeometryArea = collaboration.computation("GeometryArea", dryv.expression.area(GeometryBase.outline))
assert_type(GeometryArea, dryv.Calculation[float])
Double = collaboration.property("Double", dryv.Property.number.double())
assert_type(Field(Double).generated(GeometryArea), Field[float])

MaybeArea = collaboration.computation("MaybeArea", dryv.expression.area(GeometryBase.maybe))
assert_type(MaybeArea, dryv.Calculation[float | None])
assert_type(Field(Double).nullable().generated(MaybeArea), Field[float | None])


# Builder selections remain opaque schema handles. Entire values retain their declaration identity.
def projection_transactions(tx: dryv.Transaction[dryv.Schema]) -> dryv.Result[dryv.Schema]:
    from capability_examples.projectionflow import echo, selected

    value = tx.call("echo", echo, tx.input)
    assert_type(value, dryv.ObjectValue[dryv.Schema])
    assert_type(dryv.result(selected, value), dryv.Result[dryv.Schema])
    return dryv.result(selected, value)


def nested_compensation(step: dryv.Nested, undo: dryv.Call) -> dryv.Nested:
    assert_type(step.compensate(undo), dryv.Nested)
    return step


def computed_read_members_preserve_value_types() -> None:
    from capability_examples.readownership import ItemView

    assert_type(ItemView.score.output, dryv.Property[int])


def named_structured_values(tx: dryv.Transaction[StructuredRequest]) -> None:
    value = tx.input.field(StructuredRequest.account).field(StructuredAccount.address)
    assert_type(value, dryv.ObjectValue[StructuredAddress])
    assert_type(
        value.field(StructuredAddress.country).field(StructuredCountry.code), dryv.Value[str]
    )
    expression = dryv.Environment(StructuredCheck).field(StructuredCheck.request)
    address = expression.field(StructuredRequest.account).field(StructuredAccount.address)
    assert_type(address, dryv.ObjectExpr[StructuredAddress])
    assert_type(
        address.field(StructuredAddress.country).field(StructuredCountry.code), dryv.Expr[str]
    )
    evaluated = tx.evaluate(
        "address", StructuredAddressOf, dryv.bind(StructuredCheck.request, tx.input)
    )
    assert_type(evaluated, dryv.ObjectValue[StructuredAddress])
    assert_type(StructuredLookup.output, dryv.ValueOutput[StructuredAddress])
    output = dryv.Call(StructuredLookup).output(StructuredLookup.output)
    assert_type(
        output.field(StructuredAddress.country).field(StructuredCountry.code), dryv.FlowValue[str]
    )


def explicit_transaction_construction(tx: dryv.Transaction[TaskKey]) -> dryv.Result[TaskKey]:
    from dryv.author.transaction import Construction

    assert_type(tx.literal(None), Value[None])
    assert_type(tx.literal("task"), Value[str])
    assert_type(tx.literal([1, 2]), Value[list[int]])
    assert_type(tx.literal({"score": 1}), Value[dict[str, int]])
    assert_type(dryv.bind(Task.parent_id, tx.literal(None)), dryv.FieldBinding)
    key = tx.object(TaskKey, dryv.bind(TaskKey.id, tx.literal("task")))
    assert_type(key, Construction[TaskKey])
    assert_type(key, dryv.Construction[TaskKey])
    return dryv.result(TaskKey, key)


def schema_computation_types() -> None:
    from dryv.author.expression import ObjectComputation
    from dryv.author.read import ObjectComputed

    from capability_examples.objectcomputation import (
        Card,
        CardContext,
        CardOf,
        Details,
        Item,
        ItemContext,
        ItemOf,
        ItemView,
        Selected,
        SelectedContext,
        SelectedOf,
    )

    assert_type(ItemOf, ObjectComputation[ItemContext, Item])
    assert_type(CardOf, ObjectComputation[CardContext, Card])
    assert_type(SelectedOf, ObjectComputation[SelectedContext, dryv.Schema])
    assert_type(dryv.slot(Selected), dryv.ObjectSlot[dryv.Schema])
    assert_type(ItemView.details, ObjectComputed[Details])
    assert_type(dryv.computed(ItemOf), dryv.ObjectComputed[Item])

    def _evaluate(tx: dryv.Transaction[Item]) -> dryv.Result[Item]:
        value = tx.evaluate("item", ItemOf, dryv.bind(ItemContext.record, tx.input))
        assert_type(value, dryv.ObjectValue[Item])
        assert_type(value.field(Item.title), dryv.Value[str])
        return dryv.result(Item, value)

    assert callable(_evaluate)


def join_output_types() -> None:
    from capability_examples.joins import Message, Pair, Winner, both, winner

    assert_type(both.output(Pair.left), dryv.FlowValue[Message])
    assert_type(both.output(Pair.right).field(Message.text), dryv.FlowValue[str])
    assert_type(winner.output(Winner.message), dryv.FlowValue[Message])


def guaranteed_array_types() -> None:
    from capability_examples.arraypaths import Inputs, Item, Pick, Request

    request = Pick.input(Inputs.request)
    assert_type(request.field(Request.items).item(1), dryv.FlowValue[Item])
    assert_type(request.field(Request.items).item(1).field(Item.title), dryv.FlowValue[str])
    assert_type(request.field(Request.titles).item(0), dryv.FlowValue[str])

    def paths(tx: dryv.Transaction[Request]) -> None:
        assert_type(tx.input.field(Request.items).item(1), dryv.ObjectValue[Item])
        assert_type(tx.input.field(Request.items).item(1).field(Item.title), dryv.Value[str])
        assert_type(tx.input.field(Request.titles).item(0), dryv.Value[str])

    assert callable(paths)


def nullable_query_operands(row: dryv.Row, args: dryv.Arguments) -> None:
    from capability_examples.querymatrix import Item, Search, Status

    assert_type(row.field(Item.score).equal(args.field(Search.score)), dryv.Predicate)
    assert_type(
        row.field(Item.score).compare("greater-than", args.field(Search.score)), dryv.Predicate
    )
    assert_type(row.field(Item.state).literal(Status.OPEN), dryv.Predicate)


def group_application_types(group: dryv.Group) -> dryv.App:
    child = group.application("Child")
    assert_type(child, dryv.App)
    return child


def behavior_metadata_types() -> None:
    from dryv.author.policy import PolicyRole
    from dryv.author.policy.role import AUTHORIZATION

    from capability_examples.behavior_metadata import Denied

    assert isinstance(AUTHORIZATION, PolicyRole)
    assert_type(
        WorkspaceMember.role(AUTHORIZATION).description("Allowed"), dryv.Policy[MemberContext]
    )
    assert_type(Denied.tags("public").description("Denied"), dryv.Failure)


def policy_context_values() -> None:
    from capability_examples.policycontexts import Actor, Manage, Provided, Request

    assert_type(Manage, dryv.Policy[Provided])

    def values(tx: dryv.Transaction[Request]) -> None:
        assert_type(tx.policy(Manage, Provided.actor), dryv.ObjectValue[Actor])
        assert_type(tx.policy(Manage, Provided.id), dryv.Value[str])

    assert callable(values)


def selective_field_filter_types(use_range: bool) -> None:
    from dryv.author.query import Filter, filter

    from capability_examples.fieldfilters import Count, Flag, State, Status, Text

    assert Filter is dryv.Filter
    assert_type(dryv.Field(Count).find(filter=(filter.GREATER_THAN,)), dryv.Field[int])
    assert_type(
        dryv.Field(Count).nullable().find(filter=(filter.BETWEEN, filter.IS_NULL)),
        dryv.Field[int | None],
    )
    assert_type(dryv.Field(State).find(filter=(filter.EQUAL, filter.IN)), dryv.Field[Status])
    assert_type(dryv.Field(Flag).find(filter=(filter.NOT_IN,)), dryv.Field[bool])
    assert_type(
        dryv.Field(Text).array().nullable().find(filter=(filter.PREFIX,), search=True),
        dryv.Field[list[str] | None],
    )
    assert_type(
        dryv.Field(Count).array().find(filter=(filter.CONTAINS_ANY,)), dryv.Field[list[int]]
    )
    chosen = (filter.GREATER_THAN,) if use_range else (filter.EQUAL,)
    assert_type(dryv.Field(Count).find(filter=chosen), dryv.Field[int])


def temporal_property_rule_types() -> None:
    domain = dryv.Group("temporal_typing")
    earliest = domain.computation("Earliest", dryv.expression.value("2020-01-01"))
    limited = dryv.Property.temporal.date().between(min=earliest, max="2030-01-01")
    assert_type(domain.property("Limited", limited), dryv.Property[str])
    recent = dryv.Property.temporal.instant().past(dryv.Property.temporal.offset(days=7))
    assert_type(domain.property("Recent", recent), dryv.Property[str])
    soon = dryv.Property.temporal.instant().future(dryv.Property.temporal.offset(seconds=0.5))
    assert_type(domain.property("Soon", soon), dryv.Property[str])
    assert_type(domain.property("Score", dryv.Property.number.score()), dryv.Property[float])


def schema_record_type() -> None:
    from capability_examples.propertymatrix import Contact, MixedTuple, SchemaRecord, SchemaTuple

    assert_type(SchemaRecord, dryv.Property[dict[str, Contact]])
    assert_type(SchemaTuple, dryv.Property[tuple[Contact]])
    assert_type(MixedTuple, dryv.Property[tuple[str, Contact]])


def public_field_source_types() -> None:
    from dryv.author.schema import Source

    from capability_examples.fieldcontracts import Fill, FillInput, Id, Task, Text, User

    assert Source is dryv.Source
    configured = Source.value(Fill.output).input(
        Fill.input.field(FillInput.value), Source.current()
    )
    assert_type(configured, Source)
    assert_type(dryv.Field(Text).sources(fill=configured), dryv.Field[str])
    assert_type(dryv.Field(Id).defer("external.User.id", reason="Pending"), dryv.Field[str])
    assert_type(dryv.Field(Task).related(via=Task.owner_id).array(), dryv.Field[list[Task]])
    assert_type(User.tasks, dryv.Field[list[Task]])


def default_contract_types() -> None:
    from capability_examples.fieldcontracts import DefaultTitle, Profile, Text

    assert_type(dryv.Field(Text).default(DefaultTitle), dryv.Field[str])
    assert_type(dryv.Field(Profile).default({"name": "Ada"}), dryv.Field[Profile])
    assert_type(dryv.Field(Profile).nullable().default({"name": "Ada"}), dryv.Field[Profile | None])
    assert_type(dryv.Field(Profile).array().default([{"name": "Ada"}]), dryv.Field[list[Profile]])
    assert_type(
        dryv.Field(Profile).array().nullable().default([{"name": "Ada"}]),
        dryv.Field[list[Profile] | None],
    )


def field_selection_types() -> None:
    from dryv.author.query import Selection, select

    from capability_examples.fieldcontracts import Text

    assert Selection is dryv.Selection
    assert select.NEVER is Selection.NEVER
    assert_type(dryv.Field(Text).find(select=select.NEVER), dryv.Field[str])
    assert_type(dryv.Field(Text).find(select=select.OPTIONAL), dryv.Field[str])


def projection_schema_consumer_types() -> None:
    from dryv.author.schema import helpers as sh
    from dryv.author.type import Type

    from capability_examples.schemacontracts import (
        Envelope,
        Picked,
        ProjectedBoth,
        ProjectedFirst,
        ProjectedPair,
        ProjectedRecord,
        ProjectedTuple,
        SelectionContext,
        User,
    )

    assert_type(dryv.Field(Picked), dryv.Field[dryv.Schema])
    assert_type(dryv.Field(lambda: Picked), dryv.Field[dryv.Schema])
    assert_type(Type.ref(Picked), Type[dryv.Schema])
    assert_type(ProjectedRecord, dryv.Property[dict[str, dryv.Schema]])
    assert_type(ProjectedTuple, dryv.Property[tuple[dryv.Schema]])
    assert_type(ProjectedPair, dryv.Property[tuple[str, dryv.Schema]])
    assert_type(ProjectedFirst, dryv.Property[tuple[dryv.Schema, str]])
    assert_type(ProjectedBoth, dryv.Property[tuple[dryv.Schema, dryv.Schema]])
    assert_type(sh.Array(exact=2), dryv.Array)
    assert_type(User.title, dryv.Field[str])
    context = dryv.Environment(SelectionContext)
    value = context.field(SelectionContext.request).field(Envelope.selected)
    assert_type(value, dryv.ObjectExpr[dryv.Schema])


def query_selection_keeps_dynamic_result_schemas_explicit() -> None:
    from capability_examples.schemacontracts import ContactAddresses, ContactOwners, Named, User

    assert_type(User.title, dryv.Field[str])
    assert_type(Named.title_field(), dryv.Field[str])
    assert issubclass(ContactOwners, dryv.Schema)
    assert issubclass(ContactAddresses, dryv.Schema)


def mixed_numeric_expressions_preserve_supported_result_types() -> None:
    integer = dryv.expression.value(1)
    decimal = dryv.expression.value(2.5)
    assert_type(dryv.expression.add(integer, integer), dryv.Expr[int])
    assert_type(dryv.expression.add(integer, decimal), dryv.Expr[float])
    assert_type(dryv.expression.subtract(decimal, integer), dryv.Expr[float])
    assert_type(dryv.expression.multiply(integer, integer), dryv.Expr[int])
    assert_type(dryv.expression.divide(integer, integer), dryv.Expr[float])
    # An arbitrary mixed variadic tail retains a numeric union rather than guessing precision.
    late = dryv.expression.add(integer, integer, integer, decimal)
    assert_type(late, dryv.Expr[int] | dryv.Expr[float])
    group = dryv.Group("numeric_typing")
    calculation = group.computation("Late", late)
    assert_type(calculation, dryv.Calculation[int | float])
    reused = dryv.expression.add(dryv.expression.reference(calculation), integer)
    assert_type(reused, dryv.Expr[float])
    assert_type(dryv.expression.less_than(integer, decimal), dryv.Expr[bool])


def nullable_expression_equality_preserves_compatible_types(
    optional: dryv.Expr[str | None], required: dryv.Expr[str]
) -> None:
    null = dryv.expression.value(None)
    assert_type(dryv.expression.equal(optional, null), dryv.Expr[bool])
    assert_type(dryv.expression.equal(null, optional), dryv.Expr[bool])
    assert_type(dryv.expression.not_equal(optional, required), dryv.Expr[bool])
    assert_type(dryv.expression.not_equal(required, optional), dryv.Expr[bool])


def temporal_arithmetic_uses_existing_string_value_types() -> None:
    instant = dryv.expression.now()
    day = dryv.expression.duration(days=1)
    assert_type(dryv.expression.add(instant, day), dryv.Expr[str])
    assert_type(dryv.expression.subtract(instant, day, day), dryv.Expr[str])


def nullable_mutation_assignments_accept_null_and_present_values(
    field: dryv.Field[str | None], present: dryv.Assignment[str]
) -> None:
    assert_type(dryv.assign(field, dryv.literal_assignment(None)), dryv.MutationField)
    assert_type(dryv.assign(field, present), dryv.MutationField)


assert_type(dryv.Type.string(), dryv.Type[str])
assert_type(dryv.Type.number(), dryv.Type[float])
assert_type(dryv.Type.boolean(), dryv.Type[bool])


# Domain and facade imports expose the same scoped authentication defaults.
authenticated_app = dryv.App("authenticated-example").authenticated()
authenticated_group = dryv.Group("authenticated-example").authenticated(False)
authenticated_operation = authenticated_group.operation("Private", dryv.Operation().authenticated())


enum_group = dryv.Group("enum_typing")


@enum_group.property("DecoratedStatus", dryv.Property.enum)
class DecoratedStatus(Enum):
    pending = "pending"
    approved = "approved"


assert_type(dryv.Field(DecoratedStatus), dryv.Field[DecoratedStatus])
assert_type(dryv.field(DecoratedStatus).nullable(), dryv.Field[DecoratedStatus | None])
assert_type(
    dryv.Field(DecoratedStatus).default(DecoratedStatus.pending), dryv.Field[DecoratedStatus]
)
