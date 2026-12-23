"""Equivalent declarations authored independently in the current SDKs."""

from http import HTTPStatus

from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.author.contracts import TransactionValueState
from dryv.author.facets import RestOf
from dryv.author.modules.behavior.behavior import body as native_body
from dryv.author.modules.behavior.behavior import failure as native_failure
from dryv.author.modules.behavior.behavior import http as native_http
from dryv.author.modules.behavior.behavior import operation as native_operation
from dryv.author.modules.behavior.behavior import policy as native_policy
from dryv.author.modules.behavior.behavior import respond as native_respond
from dryv.author.modules.behavior.expressions import context as native_context
from dryv.author.modules.behavior.expressions import expression as native_expression
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.composition.composition import store as native_store
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.persistence.queries import read_query as native_read_query
from dryv.author.modules.persistence.transactions import (
    TransactionBuilder,
    TransactionInput,
    TransactionReference,
)
from dryv.author.modules.persistence.transactions import (
    transaction_query as native_transaction_query,
)
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.author.modules.schema.schemas import storage as native_storage
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_ir


def test_contexts_reads_and_defaults_match_both_existing_sdks() -> None:
    class Stores(dryv.Stores):
        main = dryv.store("main")

    domain = dryv.group("concise")
    text = domain.property("Text", dryv.property.string())

    @domain.schema("User", role=dryv.SchemaRole.ENTITY)
    class User(dryv.Schema):
        id = dryv.field(text)
        display_name = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.storage("users").primary_key(cls.id))

    @domain.schema("Task", role=dryv.SchemaRole.ENTITY)
    class Task(dryv.Schema):
        id = dryv.field(text)
        reviewer_id = dryv.field(text).nullable()
        user_id = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.storage("tasks").primary_key(cls.id))

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (dryv.relation(cls.user_id, User.id), dryv.relation(cls.reviewer_id, User.id))

    @domain.schema("Request")
    class Request(dryv.Schema):
        id = dryv.field(text)

    class ActorContext(dryv.Context):
        user_id = dryv.slot(text)

    class Check(dryv.Context):
        request = dryv.slot(Request)
        actor = dryv.slot(text)

    actor = domain.policy("Actor", provides=ActorContext)
    forbidden = domain.failure("Forbidden", "forbidden")
    allowed = domain.expression(
        "Allowed",
        contexts=Check,
        build=lambda env: dryv.expression.equal(
            env.field(Check.request).field(Request.id), env.field(Check.actor)
        ),
    )

    @dryv.shape(source=User)
    class UserView(dryv.Shape):
        display_name = dryv.column(User.display_name)

    @dryv.shape(source=Task)
    class TaskView(dryv.Shape):
        id = dryv.column(Task.id)
        user = dryv.related(Task.user_id, UserView)
        reviewer = dryv.related(Task.reviewer_id, UserView)

    domain.read("TaskList", dryv.read(Task).most(100).select(TaskView))
    lookup = domain.operation(
        "Lookup",
        dryv.operation(input=Request, output=Request)
        .requires(actor)
        .effects(reads=True, transaction=dryv.Participation.PARTICIPANT),
    )

    def steps(tx: dryv.Transaction[Request]) -> dryv.Result[Request]:
        tx.require(
            allowed,
            forbidden,
            dryv.bind(Check.request, tx.input),
            dryv.bind(Check.actor, tx.policy(actor, ActorContext.user_id)),
        )
        found = tx.call("found", lookup, dryv.bind(Request.id, tx.input.field(Request.id)))
        return dryv.result(Request, dryv.bind(Request.id, found.field(Request.id)))

    query = domain.transaction(
        "Run", isolation=dryv.Isolation.SERIALIZABLE, input=Request, output=Request, steps=steps
    )
    run = (
        dryv.operation(input=Request, output=Request)
        .query(query)
        .requires(actor)
        .failures(forbidden)
    )
    run.facets(
        dryv.OperationFacets(
            http=dryv.http.post("/tasks")
            .req(body=RestOf(Request))
            .res(HTTPStatus.OK)
            .failure(forbidden, status=HTTPStatus.FORBIDDEN)
        )
    )
    domain.feature("Endpoint").operation("Run", run)
    preview = compile_ir(
        dryv.app("concise")
        .groups(domain)
        .stores(Stores)
        .provides(lookup, run)
        .access(StoreAccess(read=True))
        .snapshot()
    )

    legacy = native_dryv.group("concise").facets(storage_store="main")
    props = legacy.properties({"Text": native_prop.string()})
    users = legacy.schemas(
        {
            "User": native_schema(
                {"id": native_field(props.Text), "display_name": native_field(props.Text)}
            )
            .role("entity")
            .facets(storage=native_storage("users").primary_key("id"))
        }
    )
    models = legacy.schemas(
        {
            "Task": native_schema(
                {
                    "id": native_field(props.Text),
                    "reviewer_id": native_field(props.Text)
                    .nullable()
                    .relation(target=lambda: users.User.field("id"), cardinality="many-to-one"),
                    "user_id": native_field(props.Text).relation(
                        target=lambda: users.User.field("id"), cardinality="many-to-one"
                    ),
                }
            )
            .role("entity")
            .facets(storage=native_storage("tasks").primary_key("id")),
            "Request": native_schema({"id": native_field(props.Text)}),
        }
    )
    policies = legacy.policies({"Actor": native_policy().provides({"user_id": props.Text})})
    failures = legacy.failures({"Forbidden": native_failure("forbidden")})
    rules = legacy.expressions(
        {
            "Allowed": native_expression.equal(
                native_context("request", "id"), native_context("actor")
            )
        }
    )
    legacy.queries(
        {
            "TaskList": native_read_query(models.Task)
            .most(100)
            .select(
                lambda row: {
                    "id": row.column(models.Task.field("id")),
                    "reviewer": row.follow(models.Task.field("reviewer_id"), users.User).select(
                        lambda user: {"display_name": user.column(users.User.field("display_name"))}
                    ),
                    "user": row.follow(models.Task.field("user_id"), users.User).select(
                        lambda user: {"display_name": user.column(users.User.field("display_name"))}
                    ),
                }
            )
        }
    )
    ops = legacy.operations(
        {
            "Lookup": native_operation()
            .inputs(models.Request)
            .outputs(models.Request)
            .requires(policies.Actor)
            .effects(reads=("main",), transaction="participant")
        }
    )

    def old_steps(tx: TransactionBuilder) -> TransactionInput:
        tx.require(
            rules.Allowed,
            {
                "request": tx.input,
                "actor": TransactionReference(
                    TransactionValueState(
                        kind="policy", policy=policies.Actor.ref(), name="user_id"
                    )
                ),
            },
            failures.Forbidden,
        )
        found = tx.call("found", ops.Lookup, {"id": tx.input.at("id")})
        return {"id": found.at("id")}

    queries = legacy.queries(
        {
            "Run": native_transaction_query(store="main", isolation="serializable")
            .input(models.Request)
            .output(models.Request)
            .steps(old_steps)
        }
    )
    old_run = (
        native_operation()
        .inputs(models.Request)
        .outputs(models.Request)
        .query(queries.Run)
        .requires(policies.Actor)
        .failures(failures.Forbidden)
    )
    old_run.facets(
        http=native_http("POST", "/tasks")
        .input(old_run.input(0), native_body())
        .output(old_run.output(0), native_respond(200))
        .failure(failures.Forbidden, 403)
    )
    ref = legacy.feature("Endpoint").operation("Run", old_run)
    baseline = compile_ir(
        native_dryv.app("concise")
        .groups(legacy)
        .stores({"main": native_store()})
        .provides(ops.Lookup, ref)
        .add_store_access("main")
        .snapshot()
    )
    assert semantic_ir_digest(preview) == semantic_ir_digest(baseline)
    assert semantic_ir_digest(preview) == semantic_ir_digest(
        typescript_ir("python-authoring-concise.ts")
    )

    from dryv.engine.contracts.semantic import DryvIR
    from dryv.engine.contracts.semantic.definitions.queries import Query, QueryRelatedSelection
    from dryv.engine.modules.semantic.query_paths import resolve_query_path
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    direct = DryvIR.model_validate_json(preview.model_dump_json(by_alias=True, exclude_none=True))
    assert semantic_ir_digest(direct) == semantic_ir_digest(preview)
    read_query = direct.queries["concise.TaskList"]
    assert isinstance(read_query, Query)
    for alias, source, optional in [("user", "user_id", False), ("reviewer", "reviewer_id", True)]:
        selected = read_query.select[alias]
        assert isinstance(selected, QueryRelatedSelection)
        assert selected.path[0].field.field == source
        target = resolve_query_path(direct, "concise.Task", selected.path)
        assert target.schema == "concise.User"
        assert target.nullable == optional
    assert validate_runtime_ir(direct).valid
    direct.schemas.pop("concise.User")
    assert not validate_runtime_ir(direct).valid
