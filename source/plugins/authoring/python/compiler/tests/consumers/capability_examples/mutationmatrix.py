"""Explicit mutation contracts, using named value ports for direct input assignments."""

from dryv.author import dryv
from dryv.author.mutation import (
    Mutation,
    assign,
    current_instant,
    default_assignment,
    from_input,
    from_policy,
    generated_uuid,
    increment,
    literal_assignment,
)
from dryv.author.operation import Input
from dryv.author.operation import OperationValue as Operation
from dryv.author.schema import Field, Schema

writes = dryv.Group("mutationmatrix")
Id = writes.property("Id", dryv.Property.string.uuid())
Text = writes.property("Text", dryv.Property.string())
Count = writes.property("Count", dryv.Property.integer())
Flag = writes.property("Flag", dryv.Property.boolean())
Instant = writes.property("Instant", dryv.Property.temporal.instant().precision("millisecond"))


class Database(dryv.Stores):
    main = dryv.Store("main")


@writes.schema("Record", role=dryv.SchemaRole.ENTITY)
class Record(Schema):
    id = Field(Id).system()
    workspace = Field(Id)
    title = Field(Text).default("Untitled")
    note = Field(Text).nullable()
    tags = Field(Text).array()
    count = Field(Count).default(0)
    deleted = Field(Flag).default(False)
    created = Field(Instant)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("records").identity(cls.id))


class CreateInput(Input):
    title = Field(Text)


class KeyInput(Input):
    id = Field(Id)


class Member(dryv.Context):
    workspace = dryv.slot(Id)


WorkspaceMember = writes.policy("WorkspaceMember", provides=Member).role(
    dryv.PolicyRole.AUTHORIZATION
)
Missing = writes.failure("Missing", "RECORD_MISSING")
Summary = writes.projection(
    "Summary",
    dryv.Projection(Record).purpose(dryv.ProjectionPurpose.READ).pick(Record.id, Record.title),
)
Create = writes.operation(
    "Create",
    Operation(input=CreateInput, output=Summary)
    .requires(WorkspaceMember)
    .effects(writes=True, transaction=dryv.Participation.PARTICIPANT),
)
Create.mutation(
    Mutation.create(Record)
    .set(
        assign(Record.id, generated_uuid()),
        assign(Record.workspace, from_policy(WorkspaceMember, Member.workspace)),
        assign(Record.title, from_input(Create.input.field(CreateInput.title))),
        assign(Record.note, literal_assignment(None)),
        assign(Record.tags, literal_assignment(["authored"])),
        assign(Record.count, literal_assignment(0)),
        assign(Record.deleted, literal_assignment(False)),
        assign(Record.created, current_instant()),
    )
    .returning(Summary)
)
Update = writes.operation(
    "Update",
    Operation(input=KeyInput, output=Record)
    .requires(WorkspaceMember)
    .failures(Missing)
    .effects(writes=True, transaction=dryv.Participation.PARTICIPANT),
)
Update.mutation(
    Mutation.update(Record)
    .select(
        assign(Record.id, from_input(Update.input.field(KeyInput.id))),
        assign(Record.workspace, from_policy(WorkspaceMember, Member.workspace)),
    )
    .set(
        assign(Record.title, default_assignment(Record.title)),
        assign(Record.count, increment(2)),
    )
    .returning(Record)
    .missing(Missing)
)
Delete = writes.operation(
    "Delete",
    Operation(input=KeyInput)
    .requires(WorkspaceMember)
    .failures(Missing)
    .effects(writes=True, transaction=dryv.Participation.PARTICIPANT),
)
Delete.mutation(
    Mutation.delete(Record)
    .select(
        assign(Record.id, from_input(Delete.input.field(KeyInput.id))),
        assign(Record.workspace, from_policy(WorkspaceMember, Member.workspace)),
    )
    .missing(Missing)
)


@writes.schema("Envelope")
class Envelope(Schema):
    record = Field(Record)


Archive = writes.operation(
    "Archive",
    Operation(input=KeyInput, output=Envelope)
    .requires(WorkspaceMember)
    .effects(writes=True, transaction=dryv.Participation.PARTICIPANT),
)
Archive.mutation(
    Mutation.soft_delete(Record)
    .select(
        assign(Record.id, from_input(Archive.input.field(KeyInput.id))),
        assign(Record.workspace, from_policy(WorkspaceMember, Member.workspace)),
    )
    .set(assign(Record.deleted, literal_assignment(True)))
    .returning(Record, envelope="record")
)


@writes.schema("SchemaCreateInput", role=dryv.SchemaRole.REQUEST)
class SchemaCreateInput(Schema):
    title = Field(Text)
    note = Field(Text).nullable()
    tags = Field(Text).array()


SchemaCreate = writes.operation(
    "SchemaCreate",
    Operation(input=SchemaCreateInput, output=Summary)
    .requires(WorkspaceMember)
    .effects(writes=True, transaction=dryv.Participation.PARTICIPANT),
)
SchemaCreate.mutation(
    Mutation.create(Record)
    .set(
        assign(Record.id, generated_uuid()),
        assign(Record.workspace, from_policy(WorkspaceMember, Member.workspace)),
        assign(Record.title, from_input(SchemaCreate.input.field(SchemaCreateInput.title))),
        assign(Record.note, from_input(SchemaCreate.input.field(SchemaCreateInput.note))),
        assign(Record.tags, from_input(SchemaCreate.input.field(SchemaCreateInput.tags))),
        assign(Record.count, literal_assignment(0)),
        assign(Record.deleted, literal_assignment(False)),
        assign(Record.created, current_instant()),
    )
    .returning(Summary)
)

app = dryv.App("mutationmatrix").groups(writes).stores(Database)
