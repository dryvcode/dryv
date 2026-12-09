"""Field contracts, field-local sources and deferred reverse navigation.

Operations supply contracts only; sources do not provide implementations or grant access.
"""

from __future__ import annotations

from dryv.author import dryv
from dryv.author.query import select
from dryv.author.schema import Field, Relation, Schema, Source

fields = dryv.Group("fieldcontracts")
Id = fields.property("Id", dryv.Property.string.uuid())
Text = fields.property("Text", dryv.Property.string())
Count = fields.property("Count", dryv.Property.integer())


class LookupInput(dryv.Input):
    id = Field(Id)


class FillInput(dryv.Input):
    value = Field(Text)


class Visibility(dryv.Context):
    actor = dryv.slot(Id)


Visible = fields.policy("Visible", provides=Visibility)
DefaultTitle = fields.computation("DefaultTitle", dryv.expression.value("Untitled"))
Codes = fields.operation("Codes", dryv.Operation(output=Text, array=True))
Fill = fields.operation("Fill", dryv.Operation(input=FillInput, output=Text))


@fields.schema("User")
class User(Schema):
    id = Field(Id)
    title = Field(Text).required()
    nickname = Field(Text).optional()
    note = Field(Text).nullable()
    maybe_note = Field(Text).optional().nullable()
    default_title = Field(Text).default("Untitled")
    calculated_title = Field(Text).default(DefaultTitle)
    default_note = Field(Text).nullable().default(None)
    labels = Field(Text).array(min=1, max=10)
    pair = Field(Count).array(2)
    optional_labels = Field(Text).optional().array()
    nullable_labels = Field(Text).array().nullable()
    system_value = Field(Text).system()
    initial_value = Field(Text).create_only()
    context_value = Field(Text).context()
    transition_value = Field(Text).transition()
    private_value = Field(Text).sensitive()
    described = (
        Field(Text)
        .description("A display label")
        .tags("public")
        .explain(dryv.Explanation.Kind.HINT, "Use a concise label")
    )
    protected = Field(Text).policy(read=Visible)
    editable = Field(Text).policy(write=Visible)
    protected_both = Field(Text).policy(read=Visible, write=Visible)
    selected_default = Field(Text).query(select=select.DEFAULT)
    selected_optional = Field(Text).query(select=select.OPTIONAL)
    selected_never = Field(Text).query(select=select.NEVER)
    searchable = Field(Text).query(
        filter=(dryv.Filter.EQUAL, dryv.Filter.CONTAINS), sort=True, search=True
    )
    imported = Field.unknown()
    extra = Field.dynamic().optional()
    location = Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326)
    suggested = Field(Text).sources(options=Source.options(Codes.output))
    filled = Field(Text).sources(
        value=Source.value(Fill.output).input(Fill.input.field(FillInput.value), Source.current()),
        sibling=lambda: Source.value(Fill.output).input(
            Fill.input.field(FillInput.value), User.title
        ),
    )
    selected = Field(Id).sources(
        resolver=lambda: Source.resolve(FindUser.output).input(
            FindUser.input.field(LookupInput.id), Source.current()
        ),
    )
    tasks: Field[list[Task]] = (
        Field(lambda: Task)
        .related(via=lambda: Task.owner_id, inverse=lambda: User.id, cardinality="one-to-many")
        .array()
    )
    external_id = Field(Id).defer(
        "external.Account.id", reason="Account contract is composed elsewhere"
    )


@fields.schema("Task")
class Task(Schema):
    id = Field(Id)
    owner_id: Field[str] = Field(Id)
    owner = Field(User)

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (dryv.relation(cls.owner_id, User.id),)


FindUser: dryv.Operation[dryv.InputPort[LookupInput], dryv.OutputPort[User]] = fields.operation(
    "FindUser", dryv.Operation(input=LookupInput, output=User)
)


@fields.schema("Profile")
class Profile(Schema):
    name = Field(Text)


@fields.schema("Preferences")
class Preferences(Schema):
    profile = Field(Profile).default({"name": "Ada"})
    maybe_profile = Field(Profile).nullable().default({"name": "Grace"})
    profiles = Field(Profile).array().default([{"name": "Ada"}, {"name": "Grace"}])
    maybe_profiles = Field(Profile).array().nullable().default([{"name": "Ada"}])
    no_profile = Field(Profile).nullable().default(None)


AreaValue = fields.property("Area", dryv.Property.number.double())


@fields.schema("Boundary", abstract=True)
class Boundary(Schema):
    outline = Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)
    maybe_outline = Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326).nullable()


Area = fields.computation("Area", dryv.expression.area(Boundary.outline))
MaybeArea = fields.computation("MaybeArea", dryv.expression.area(Boundary.maybe_outline))
Center = fields.computation("Center", dryv.expression.centroid(Boundary.outline))
Envelope = fields.computation("Envelope", dryv.expression.envelope(Boundary.outline))


@fields.schema("ComputedBoundary")
class ComputedBoundary(Boundary):
    area = Field(AreaValue).generated(Area).system()
    maybe_area = Field(AreaValue).nullable().generated(MaybeArea)
    center = Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326).generated(Center)
    envelope = Field.geometry(shape=dryv.GeometryKind.ANY, srid=4326).generated(Envelope)


@fields.schema("Geometries")
class Geometries(Schema):
    any_shape = Field.geometry(shape=dryv.GeometryKind.ANY, srid=4326)
    point = Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326)
    line = Field.geometry(shape=dryv.GeometryKind.LINESTRING, srid=4326)
    polygon = Field.geometry(shape=dryv.GeometryKind.POLYGON, srid=4326)
    points = Field.geometry(shape=dryv.GeometryKind.MULTIPOINT, srid=4326)
    lines = Field.geometry(shape=dryv.GeometryKind.MULTILINESTRING, srid=4326)
    polygons = Field.geometry(shape=dryv.GeometryKind.MULTIPOLYGON, srid=4326)
    collection = Field.geometry(shape=dryv.GeometryKind.COLLECTION, srid=4326)
    xyz = Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326, axes=dryv.GeometryAxes.XYZ)
    xym = Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326, axes=dryv.GeometryAxes.XYM)
    xyzm = Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326, axes=dryv.GeometryAxes.XYZM)
    geography = Field.geometry(shape=dryv.GeometryKind.POINT, srid=4326, geography=True)


app = dryv.App("fieldcontracts").groups(fields)
