"""Independent native Python declarations retain the pre-rewrite semantic baseline."""

from dryv.author.contracts import AuthorState, CanonicalValue, TransactionValueState
from dryv.author.modules.behavior.behavior import operation
from dryv.author.modules.composition.composition import dryv, store
from dryv.author.modules.foundation.properties import prop
from dryv.author.modules.persistence.transactions import (
    TransactionBuilder,
    TransactionInput,
    TransactionReference,
    transaction_query,
)
from dryv.author.modules.schema.schemas import field, schema


def reference() -> AuthorState:
    domain = dryv.group("construction").facets(storage_store="main")
    values = domain.properties(
        {"Text": prop.string(), "Count": prop.number.integer(), "Flag": prop.boolean()}
    )
    compound = domain.properties(
        {
            "Pair": prop.tuple(values.Text, values.Count),
            "Scores": prop.record(values.Text, values.Count),
            "State": prop.enum({"OPEN": "open", "CLOSED": "closed"}),
            "Profile": prop.composite({"city": field(values.Text), "active": field(values.Flag)}),
        }
    )
    models = domain.schemas(
        {
            "Request": schema({"label": field(values.Text)}),
            "Result": schema(
                {
                    "note": field(values.Text).nullable(),
                    "profile": field(compound.Profile),
                    "tags": field(values.Text).array(min=1, max=3),
                    "pair": field(compound.Pair),
                    "scores": field(compound.Scores),
                    "state": field(compound.State),
                }
            ),
        }
    )
    operations = domain.operations(
        {
            "Echo": operation()
            .inputs(models.Result)
            .outputs(models.Result)
            .effects(reads=("main",), transaction="participant"),
        }
    )

    def literal(value: CanonicalValue) -> TransactionReference:
        return TransactionReference(TransactionValueState(kind="literal", value=value))

    def build(tx: TransactionBuilder) -> TransactionInput:
        return tx.call(
            "echo",
            operations.Echo,
            {
                "note": literal(None),
                "profile": {"city": tx.input.at("label"), "active": literal(True)},
                "tags": literal(["authored", "typed"]),
                "pair": literal(["first", 1]),
                "scores": literal({"first": 1}),
                "state": literal("open"),
            },
        )

    domain.queries(
        {
            "Build": transaction_query(store="main")
            .input(models.Request)
            .output(models.Result)
            .steps(build)
        }
    )
    return (
        dryv.app("construction")
        .groups(domain)
        .stores({"main": store()})
        .provides(operations.Echo)
        .add_store_access("main")
        .snapshot()
    )
