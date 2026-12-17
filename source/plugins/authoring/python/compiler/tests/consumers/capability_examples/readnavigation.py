"""Forward and reverse relationships in selections, filters and counts."""

from dryv.author import dryv

navigation = dryv.Group("readnavigation")
Id = navigation.property("Id", dryv.Property.string.uuid())
Text = navigation.property("Text", dryv.Property.string())
Count = navigation.property("Count", dryv.Property.number.uint32())


class Database(dryv.Stores):
    main = dryv.Store("main")


@navigation.schema("Team")
class Team(dryv.Schema):
    id = dryv.Field(Id)
    name = dryv.Field(Text)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("teams"))


@navigation.schema("Member")
class Member(dryv.Schema):
    id = dryv.Field(Id)
    team = dryv.Field(Id)
    name = dryv.Field(Text)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("members"))

    @classmethod
    def relations(cls) -> tuple[dryv.Relation, ...]:
        return (dryv.relation(cls.team, Team.id),)


@dryv.shape(source=Team)
class TeamName(dryv.Shape):
    name = dryv.column(Team.name)


@dryv.shape(source=Member)
class MemberRow(dryv.Shape):
    id = dryv.column(Member.id)
    team = dryv.related(Member.team, TeamName)


@dryv.shape(source=Team)
class TeamRow(dryv.Shape):
    name = dryv.column(Team.name)
    members = dryv.reverse(Member.team, MemberRow)
    named = dryv.count(
        Member.team,
        target=Member,
        value=Count,
        reverse=True,
        where=lambda row, args: (row.field(Member.name).literal("Ada"),),
    )


Members = navigation.read(
    "Members",
    dryv.Read(Member)
    .most(100)
    .select(MemberRow)
    .where(lambda row, args: (row.follow(Member.team, Team).field(Team.name).literal("Core"),)),
)
Teams = navigation.read(
    "Teams",
    dryv.Read(Team)
    .most(100)
    .select(TeamRow)
    .where(lambda row, args: (row.reverse(Member.team).field(Member.name).literal("Ada"),)),
)
app = dryv.App("readnavigation").groups(navigation).stores(Database)
