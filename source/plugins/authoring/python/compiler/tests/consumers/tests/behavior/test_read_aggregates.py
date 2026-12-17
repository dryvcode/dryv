"""Aggregate and exists selections lower to the canonical read selections."""

from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic.definitions.queries import (
    Query,
    QueryAggregateSelection,
    QueryExistsSelection,
)
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _app() -> dryv.App:
    group = dryv.Group("aggregates")
    Id = group.property("Id", dryv.Property.string.uuid())
    Text = group.property("Text", dryv.Property.string())
    Amount = group.property("Amount", dryv.Property.number.double())
    Flag = group.property("Flag", dryv.Property.boolean())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @group.schema("Account", role=dryv.SchemaRole.ENTITY)
    class Account(dryv.Schema):
        id = dryv.Field(Id)
        name = dryv.Field(Text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("accounts"))

    @group.schema("Entry", role=dryv.SchemaRole.ENTITY)
    class Entry(dryv.Schema):
        id = dryv.Field(Id)
        account = dryv.Field(Id)
        amount = dryv.Field(Amount)
        memo = dryv.Field(Text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("entries"))

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (dryv.relation(cls.account, Account.id),)

    @dryv.shape(source=Account)
    class AccountRow(dryv.Shape):
        name = dryv.column(Account.name)
        balance = dryv.Sum(Entry.account, target=Entry, of=Entry.amount, value=Amount, reverse=True)
        largest = dryv.Max(Entry.account, target=Entry, of=Entry.amount, value=Amount, reverse=True)
        used = dryv.Exists(
            Entry.account,
            target=Entry,
            value=Flag,
            reverse=True,
            where=lambda row, args: (row.field(Entry.memo).literal("paid"),),
        )

    group.read("Accounts", dryv.Read(Account).most(100).select(AccountRow))
    return dryv.App("aggregates").groups(group).stores(Database)


def test_aggregates_and_exists_lower_and_validate() -> None:
    ir = compile_ir(_app().snapshot())
    assert validate_runtime_ir(ir).valid
    query = ir.queries["aggregates.Accounts"]
    assert isinstance(query, Query)
    balance = query.select["balance"]
    assert isinstance(balance, QueryAggregateSelection)
    assert (balance.function, balance.field.field) == ("sum", "amount")
    assert isinstance(query.select["largest"], QueryAggregateSelection)
    used = query.select["used"]
    assert isinstance(used, QueryExistsSelection) and len(used.where) == 1
