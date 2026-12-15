from __future__ import annotations

from collections.abc import Callable
from typing import cast

import pytest

from dryv.author import dryv as Dryv
from dryv.author.contracts import (
    ComparisonExpressionState,
    DeclRef,
    LiteralExpressionState,
    OperationInputBindingState,
    OperationPortRefState,
    OperationState,
    PolicyState,
    PresentPartState,
    SchemaState,
    UnaryExpressionState,
)
from dryv.author.modules.behavior.behavior import operation as operation
from dryv.author.modules.behavior.behavior import policy as policy
from dryv.author.modules.behavior.behavior import rpc as rpc
from dryv.author.modules.behavior.behavior import scope_binding as scope_binding
from dryv.author.modules.behavior.expressions import expression as expression
from dryv.author.modules.composition.composition import GroupDeclaration
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.composition.composition import feature as feature
from dryv.author.modules.foundation.core import AuthoringError as AuthoringError
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.interaction.interaction import output_from as output_from
from dryv.author.modules.interaction.interaction import part as part
from dryv.author.modules.interaction.interaction import view as view
from dryv.author.modules.schema.schemas import StorageIndexInput
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import schema as schema


def _state(name: str, registry: str, *groups: GroupDeclaration) -> object:
    app = dryv.app("test").groups(*groups)
    return next(
        item.state
        for item in app.snapshot().declarations
        if item.name == name and item.registry == registry
    )


def test_an_rpc_facet_keeps_an_optional_method_and_description() -> None:
    plain = operation().facets(rpc=rpc())
    named = operation().facets(rpc=rpc("files.fetch").description("Fetch a file"))
    plain_rpc = plain.to_state().facets.rpc
    named_rpc = named.to_state().facets.rpc
    assert plain_rpc is not None and plain_rpc.method is None
    assert named_rpc is not None
    assert (named_rpc.method, named_rpc.description) == ("files.fetch", "Fetch a file")
    with pytest.raises(AuthoringError):
        rpc("  ")


def test_feature_registration_names_group_and_feature() -> None:
    users = dryv.group("users")
    accounts = users.feature("Accounts")
    ids = accounts.properties({"Id": prop.string.uuid()})
    accounts.schemas({"User": schema({"id": field(ids.Id)})})
    users.schemas({"Audit": schema({"id": field(ids.Id)})})

    user = _state("User", "schemas", users)
    audit = _state("Audit", "schemas", users)

    assert isinstance(user, SchemaState) and isinstance(audit, SchemaState)
    assert user.group == users.ref()
    assert user.feature is not None and user.feature.kind == "feature"
    assert audit.feature is None


def test_unregistered_feature_cannot_own_declarations() -> None:
    with pytest.raises(AuthoringError, match="registered on a Group"):
        feature().schemas({"User": schema()})


def test_declaration_cannot_belong_to_two_features() -> None:
    users = dryv.group("users")
    user = schema()
    users.feature("Accounts").schemas({"User": user})

    with pytest.raises(AuthoringError):
        users.feature("Billing").schemas({"Other": user})


def test_group_registration_names_are_unique_across_feature_and_group() -> None:
    users = dryv.group("users")
    users.feature("Accounts").schemas({"User": schema()})

    with pytest.raises(AuthoringError, match=r"duplicate users\.schemas"):
        users.schemas({"User": schema()})


def test_policies_register_a_mapping_or_set_scope_policies() -> None:
    users = dryv.group("users")
    registered = users.policies({"Admin": policy().description("Administrators")})
    assert users.policies(registered.Admin) is users

    state = _state("Admin", "policies", users)
    assert isinstance(state, PolicyState) and state.description == "Administrators"
    assert users.to_state().policies == (registered.Admin.ref(),)


def test_operation_scope_requires_explicit_policy_value_bindings() -> None:
    users = dryv.group("users")
    ids = users.properties({"Id": prop.string.uuid()})
    models = users.schemas({"User": schema({"id": field(ids.Id)})})
    policies = users.policies({"CurrentUser": policy().provides({"id": ids.Id})})

    binding = scope_binding(models.User.field("id"), policies.CurrentUser, "id")
    state = operation().requires(policies.CurrentUser).scope(binding).to_state()

    assert state.scope is not None
    assert state.scope.bindings[0].target.schema == models.User.ref()
    assert state.scope.bindings[0].source.policy == policies.CurrentUser.ref()
    with pytest.raises(AuthoringError, match="scope value name"):
        scope_binding(models.User.field("id"), policies.CurrentUser, " ")
    with pytest.raises(AuthoringError, match="at least one binding"):
        operation().scope()


def test_operation_handles_expose_typed_ports() -> None:
    core = dryv.group("core")
    ops = core.operations({"Ping": operation()})

    port = ops.Ping.output(0)

    assert port == OperationPortRefState(ops.Ping.ref(), "output", 0)
    with pytest.raises(AuthoringError):
        ops.Ping.input(-1)


def test_expression_declarations_inline_and_handles_reference() -> None:
    core = dryv.group("core")
    refs = core.expressions({"Yes": expression.value(True)})

    inline = expression.equal(expression.value(1), expression.value(1)).node()
    referenced = expression.not_(refs.Yes).node()

    assert isinstance(inline, ComparisonExpressionState)
    assert isinstance(referenced, UnaryExpressionState)
    assert inline.left == LiteralExpressionState(1)
    assert isinstance(referenced.value, DeclRef)


def test_explicit_group_components_preserve_names() -> None:
    assert dryv.group("a.b").group_name() == "a.b"
    with pytest.raises(AuthoringError, match="must not be empty"):
        dryv.group("a..b")


def test_string_formats_are_a_closed_vocabulary() -> None:
    assert prop.string.email().to_state().format == "email"
    with pytest.raises(AuthoringError, match="use text with a pattern instead"):
        invalid_format = cast(Callable[[str], object], prop.string.format)
        invalid_format("postcode")


def test_feature_failure_defaults_distinguish_reads_from_mutations() -> None:
    from dryv.author.modules.behavior.behavior import failure as failure
    from dryv.author.modules.behavior.behavior import http as http
    from dryv.author.modules.behavior.failure_profile import failure_profile as failure_profile
    from dryv.author.modules.behavior.failure_profile import map_failure as map_failure
    from dryv.author.modules.persistence.persistence import database_failure as database_failure
    from dryv.author.modules.persistence.persistence import mutation as mutation

    group = dryv.group("folders")
    failures = group.failures({"Missing": failure("missing"), "Conflict": failure("conflict")})
    folder = group.schemas({"Folder": schema({})}).Folder
    folders = group.feature("Folders").failure_defaults(
        failure_profile().http(
            map_failure(failures.Missing, 404), map_failure(failures.Conflict, 409)
        ),
        writes=failure_profile().database(database_failure("referenced", failures.Conflict)),
    )
    read = operation().facets(http=http("GET", "/folders"))
    folders.operation("List", read)
    read_http = read.to_state().facets.http
    assert read_http is not None and not read_http.failures

    delete = operation().mutation(mutation.delete(folder).missing(failures.Missing))
    delete.facets(http=http("DELETE", "/folders").failure(failures.Conflict, 422))
    folders.operation("Delete", delete)
    state = delete.to_state()
    assert set(state.failures) == {failures.Conflict.ref(), failures.Missing.ref()}
    assert state.facets.http is not None
    assert [item.status for item in state.facets.http.failures] == [422, 404]


def test_enum_list_matches_explicit_identity_mapping() -> None:
    assert (
        prop.enum(["active", "disabled"]).to_state().values
        == prop.enum({"active": "active", "disabled": "disabled"}).to_state().values
    )
    assert prop.enum({"InProgress": "in-progress"}).to_state().values["InProgress"].value == (
        "in-progress"
    )


def test_enum_rejects_invalid_keys_and_duplicate_list_entries() -> None:
    for invalid in ("1st", "1-in-progress", "-pending", ".pending", "$pending"):
        with pytest.raises(AuthoringError, match="invalid enum member key"):
            prop.enum([invalid])
    with pytest.raises(AuthoringError, match="invalid enum member key"):
        prop.enum({"1st": 1})
    with pytest.raises(AuthoringError, match="duplicate enum member"):
        prop.enum(["active", "active"])


def test_enum_list_normalizes_kebab_case_keys() -> None:
    members = prop.enum(["in-progress", "waiting-for-review"]).to_state().values
    assert {key: member.value for key, member in members.items()} == {
        "in_progress": "in-progress",
        "waiting_for_review": "waiting-for-review",
    }
    with pytest.raises(AuthoringError, match="duplicate enum member"):
        prop.enum(["in-progress", "in_progress"])


def test_present_part_supplies_operation_inputs_from_view_context() -> None:
    core = dryv.group("core")
    ids = core.properties({"Id": prop.string.uuid()})
    ops = core.operations({"Find": operation()})
    detail = (
        view()
        .contexts({"orderId": ids.Id})
        .parts({"found": part.present(output_from(ops.Find.output(0))).context({0: "orderId"})})
    )
    core.views({"Detail": detail})

    state = detail.to_state().parts["found"]

    assert isinstance(state, PresentPartState)
    assert state.context == (
        OperationInputBindingState(
            OperationPortRefState(ops.Find.ref(), "input", 0),
            detail.context_ref("orderId"),
        ),
    )


def test_present_part_rejects_an_unknown_view_context() -> None:
    core = dryv.group("core")
    ops = core.operations({"Find": operation()})
    detail = view().parts(
        {"found": part.present(output_from(ops.Find.output(0))).context({0: "missing"})}
    )
    core.views({"Detail": detail})

    with pytest.raises(AuthoringError):
        detail.to_state()


def test_increment_is_an_assignment_and_rejects_zero() -> None:
    from dryv.author.modules.persistence.persistence import increment as increment

    assert increment(3).kind == "increment" and increment(3).by == 3
    assert increment().by == 1
    with pytest.raises(AuthoringError):
        increment(0)


def test_index_options_and_geography_are_checked_and_kept() -> None:
    from dryv.author.modules.schema.schemas import geometry as geometry
    from dryv.author.modules.schema.schemas import storage as storage

    facet = storage("places").indexes(
        {"fields": ["name"], "operator_class": "text_pattern_ops"},
        {"fields": ["name"], "method": "gin", "text_search": "english"},
    )
    indexes = facet.to_state().indexes
    assert indexes is not None
    first, second = indexes
    assert first.operator_class == "text_pattern_ops" and first.text_search is None
    assert second.text_search == "english" and second.method == "gin"
    invalid_indexes: tuple[StorageIndexInput, ...] = (
        {"fields": ["a"], "method": "brin", "text_search": "english"},
        {"fields": ["a", "b"], "method": "gin", "text_search": "english"},
        {"fields": ["a"], "text_search": "English Config", "method": "gin"},
        {"fields": ["a"], "method": "gin", "text_search": "english", "operator_class": "x"},
    )
    for bad in invalid_indexes:
        with pytest.raises(AuthoringError):
            storage("p").indexes(bad)
    assert geometry(shape="point", srid=4326, geography=True).geography is True
    assert geometry(shape="point", srid=4326).geography is None


def test_merging_registration_maps_rejects_a_repeated_name() -> None:
    from dryv.author.modules.foundation.core import merge_registrations as merge_registrations

    assert merge_registrations({"A": 1}, {"B": 2}) == {"A": 1, "B": 2}
    with pytest.raises(AuthoringError, match="duplicate registration name 'A'"):
        merge_registrations({"A": 1}, {"A": 2})


def test_response_headers_are_checked_and_kept() -> None:
    from dryv.author.modules.behavior.behavior import respond as respond
    from dryv.author.modules.behavior.behavior import response_header as response_header

    output = respond(
        200, headers=[response_header("ETag", field="tag"), response_header("X-Mode", value="a")]
    )
    assert [(h.name, h.field, h.value) for h in output.headers] == [
        ("ETag", "tag", None),
        ("X-Mode", None, "a"),
    ]
    with pytest.raises(AuthoringError):
        response_header("ETag")
    with pytest.raises(AuthoringError):
        response_header("Bad Name", value="x")
    with pytest.raises(AuthoringError):
        respond(
            200, headers=[response_header("ETag", value="a"), response_header("etag", value="b")]
        )


def test_a_scope_offers_rpc_unless_an_operation_leaves_itself_out() -> None:
    daemon = Dryv.Group("daemon")
    daemon.rpc(Dryv.Rpc())
    daemon.operation("Read", Dryv.Operation())
    debug = daemon.operation("Debug", Dryv.Operation())
    debug.facets(Dryv.OperationFacets(rpc=None))
    states = {
        item.name: item.state.facets.rpc
        for item in Dryv.App("test").groups(daemon).snapshot().declarations
        if isinstance(item.state, OperationState)
    }
    assert states["Read"] is not None and states["Read"].method is None
    assert states["Debug"] is None
    with pytest.raises(AuthoringError):
        daemon.rpc(Dryv.Rpc("files.fetch"))
