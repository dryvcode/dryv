"""Defaults, typed contexts, shapes, and concise HTTP authoring regressions."""

import sys
from pathlib import Path
from typing import cast

import pytest
from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.author.http import Response
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.persistence.stores import current
from dryv.author.modules.persistence.transaction import Transaction
from dryv.author.modules.persistence.transaction_values import Scope
from dryv.author.modules.persistence.transactions import TransactionBuilder
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.schemas import effective_storage_store
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from collaboration.behavior import (
    Forbidden,
    InAuthorizedWorkspace,
    MemberContext,
    WorkspaceCheck,
    WorkspaceMember,
)
from collaboration.models import MoveTaskInput


class Main(dryv.Stores):
    main = dryv.store("main")


class Audit(dryv.Stores):
    audit = dryv.store("audit")


class Both(dryv.Stores):
    primary = dryv.store("main")
    history = dryv.store("audit")


def test_no_store_does_not_create_a_default_or_persistence() -> None:
    group = dryv.group("plain")
    text = group.property("Text", dryv.property.string())

    @group.schema("Payload")
    class Payload(dryv.Schema):
        title = dryv.field(text)

    operation = group.operation("Noop", dryv.operation())
    ir = compile_ir(dryv.app("plain").groups(group).provides(operation).snapshot())
    assert not ir.stores
    assert ir.schemas["plain.Payload"].facets is None
    assert ir.operations["plain.Noop"].effects is None
    assert not ir.applications["plain"].stores
    assert Payload.title.owner is Payload


def test_sole_store_is_inherited_by_schema_effects_and_access() -> None:
    group = dryv.group("single")
    text = group.property("Text", dryv.property.string())

    @group.schema("Entity", role=dryv.SchemaRole.ENTITY)
    class Entity(dryv.Schema):
        id = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.storage("entities").primary_key(cls.id))

    operation = group.operation("Write", dryv.operation().effects(writes=True))
    app = (
        dryv.app("single")
        .groups(group)
        .stores(Main)
        .provides(operation)
        .access(StoreAccess(read=True, write=True))
    )
    ir = compile_ir(app.snapshot())
    assert effective_storage_store(ir, "single.Entity") == "main"
    assert ir.schemas["single.Entity"].facets is not None
    assert ir.schemas["single.Entity"].facets.storage is not None
    assert ir.schemas["single.Entity"].facets.storage.store is None
    effects = ir.operations["single.Write"].effects
    assert effects is not None and effects.transaction == "forbidden"
    assert not effects.reads and [item.ref for item in effects.writes] == ["#/stores/main"]
    assert ir.applications["single"].stores[0].write


def test_multiple_stores_are_only_an_error_when_a_default_is_needed() -> None:
    group = dryv.group("multiple")
    operation = group.operation("Noop", dryv.operation())
    app = dryv.app("multiple").groups(group).stores(Both)
    assert set(compile_ir(app.snapshot()).stores) == {"main", "audit"}
    operation.effects(reads=True)
    with pytest.raises(native_AuthoringError, match="unambiguous default"):
        app.snapshot()
    operation.effects(reads=(Both.history,))
    assert validate_runtime_ir(compile_ir(app.snapshot())).valid
    with pytest.raises(native_AuthoringError, match="unambiguous default"):
        app.access(StoreAccess(read=True)).snapshot()


def test_nested_group_and_schema_overrides_win_over_app_default() -> None:
    parent = dryv.group("parent")
    parent.scope.storage(dryv.StorageScope(store=Both.history))
    child = dryv.group("child").parent(parent)
    text = parent.property("Text", dryv.property.string())

    @child.schema("DefaultEntity", role=dryv.SchemaRole.ENTITY)
    class DefaultEntity(dryv.Schema):
        id = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.storage("default_entities").primary_key(cls.id))

    @child.schema("ExplicitEntity", role=dryv.SchemaRole.ENTITY)
    class ExplicitEntity(dryv.Schema):
        id = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.storage("explicit_entities", store=Both.primary).primary_key(cls.id)
            )

    operation = child.operation("Read", dryv.operation().effects(reads=True))
    app = (
        dryv.app("nested")
        .groups(child, parent)
        .stores(Both, default=Both.primary)
        .provides(operation)
    )
    ir = compile_ir(app.snapshot())
    assert effective_storage_store(ir, "child.DefaultEntity") == "audit"
    assert effective_storage_store(ir, "child.ExplicitEntity") == "main"
    assert ir.operations["child.Read"].effects is not None
    assert ir.operations["child.Read"].effects.reads[0].ref == "#/stores/audit"
    assert not ir.applications["nested"].stores


def test_store_resolution_is_recomputed_after_composition_changes_and_failure() -> None:
    group = dryv.group("recompute")
    group.operation("Read", dryv.operation().effects(reads=True))
    app = dryv.app("recompute").groups(group).stores(Main)
    first = compile_ir(app.snapshot())
    app.stores(Audit)
    with pytest.raises(native_AuthoringError, match="unambiguous default"):
        app.snapshot()
    group.scope.storage(dryv.StorageScope(store=Main.main))
    assert (
        compile_ir(app.snapshot()).operations["recompute.Read"].effects
        == first.operations["recompute.Read"].effects
    )
    with pytest.raises(native_AuthoringError, match="snapshot"):
        current()


def test_store_declaration_identity_and_collection_rules() -> None:
    group = dryv.group("identity")
    group.operation("Read", dryv.operation().effects(reads=(Both.primary,)))
    with pytest.raises(native_AuthoringError, match="not composed"):
        dryv.app("identity").groups(group).stores(Main).snapshot()
    with pytest.raises(native_AuthoringError, match="Default store is not composed"):
        dryv.app("identity").groups(group).stores(Main, default=Audit.audit).snapshot()
    with pytest.raises(native_AuthoringError, match="Duplicate store"):
        dryv.app("identity").stores(Main, Both)
    with pytest.raises(native_AuthoringError, match="inheritance"):

        class Invalid(Main):
            pass

        assert Invalid.main.name == "main"
    with pytest.raises((RuntimeError, native_AuthoringError), match=r"reused|__set_name__"):

        class Reuse(dryv.Stores):
            copied = Main.main

        assert Reuse.copied.name == "main"
    assert Main.main.origin is not None and Main.main.origin.path.endswith("test_concise.py")


def test_shared_group_defaults_are_checked_in_a_project_without_leaking_between_apps() -> None:
    group = dryv.group("shareddefaults")
    group.operation("Read", dryv.operation().effects(reads=True))
    first = dryv.app("first").groups(group).stores(Main)
    second = dryv.app("second").groups(group).stores(Audit)
    assert compile_ir(first.snapshot()).operations["shareddefaults.Read"].effects is not None
    assert compile_ir(second.snapshot()).operations["shareddefaults.Read"].effects is not None
    project = dryv.project("shareddefaults").apps(first, second)
    with pytest.raises(native_AuthoringError, match="conflicting app defaults"):
        project.snapshot()
    second.stores(Main, default=Audit.audit)
    group.scope.storage(dryv.StorageScope(store=Main.main))
    assert validate_runtime_ir(compile_ir(project.snapshot())).valid


def test_default_based_capture_preserves_effective_meaning() -> None:
    root = Path(__file__).resolve().parents[2]
    captured = capture_author_entrypoint(str(root / "author.py"), python_executable=sys.executable)
    ir = compile_ir(captured.state)
    from author import app

    direct = compile_ir(app.snapshot())
    assert semantic_ir_digest(direct) == semantic_ir_digest(ir)
    for name in ("Task", "User", "Workspace", "Membership", "TaskDependency"):
        assert effective_storage_store(ir, f"collaboration.{name}") == "main"
    state = next(item.state for item in captured.state.declarations if item.name == "MoveTaskPlan")
    from dryv.author.contracts import TransactionQueryState

    assert isinstance(state, TransactionQueryState)
    assert state.store.ref == "#/stores/main" and state.isolation == "serializable"


def test_context_ownership_completeness_and_scopes() -> None:
    from collaboration.values import WorkspaceId

    class Foreign(dryv.Context):
        workspace_id = dryv.slot(WorkspaceId)

    tx = Transaction(TransactionBuilder(), MoveTaskInput, Scope())
    with pytest.raises(native_AuthoringError, match="different context"):
        tx.policy(WorkspaceMember, Foreign.workspace_id)
    with pytest.raises(native_AuthoringError, match="Missing context"):
        tx.require(InAuthorizedWorkspace, Forbidden)
    binding = dryv.bind(WorkspaceCheck.request, tx.input)
    with pytest.raises(native_AuthoringError, match="Duplicate context"):
        tx.require(InAuthorizedWorkspace, Forbidden, binding, binding)
    foreign_tx = Transaction(TransactionBuilder(), MoveTaskInput, Scope())
    with pytest.raises(native_AuthoringError, match="escaped"):
        tx.require(
            InAuthorizedWorkspace, Forbidden, dryv.bind(WorkspaceCheck.request, foreign_tx.input)
        )
    with pytest.raises(native_AuthoringError, match="different context"):
        dryv.Environment(WorkspaceCheck).field(MemberContext.workspace_id)


def test_shape_selection_checks_sources_and_reuse() -> None:
    from collaboration.behavior import TaskView
    from collaboration.models import Task, User

    with pytest.raises(native_AuthoringError, match="different source"):
        dryv.read(User).select(TaskView)
    with pytest.raises(native_AuthoringError, match="Duplicate read"):
        dryv.read(Task).select(Task.id, Task.id)
    shared = dryv.column(User.display_name)

    @dryv.shape(source=User)
    class One(dryv.Shape):
        name = shared

    with pytest.raises((RuntimeError, native_AuthoringError), match=r"reused|__set_name__"):

        class Two(dryv.Shape):
            name = shared

        assert Two.name.owner is Two
    assert One.name.owner is One


def test_http_factories_keep_canonical_verbs_and_validate_status_values() -> None:
    for builder, method in [
        (dryv.http.get, "GET"),
        (dryv.http.post, "POST"),
        (dryv.http.put, "PUT"),
        (dryv.http.patch, "PATCH"),
        (dryv.http.delete, "DELETE"),
        (dryv.http.head, "HEAD"),
        (dryv.http.options, "OPTIONS"),
        (dryv.http.trace, "TRACE"),
    ]:
        assert builder("/items").raw.to_state().method == method
    assert Response(299).status == 299
    with pytest.raises(dryv.AuthoringError, match="status number"):
        Response(True)


def test_recursive_shapes_are_rejected_before_lowering() -> None:
    from collaboration.models import Task

    @dryv.shape(source=Task)
    class Leaf(dryv.Shape):
        id = dryv.column(Task.id)

    @dryv.shape(source=Task)
    class Recursive(dryv.Shape):
        parent = dryv.related(Task.parent_id, Leaf)

    cast(dryv.Related[dryv.Shape], Recursive.parent).target = Recursive
    with pytest.raises(native_AuthoringError, match="Recursive read"):
        dryv.read(Task).select(Recursive)


def test_transaction_defaults_are_deferred_and_do_not_imply_isolation() -> None:
    group = dryv.group("deferred")
    text = group.property("Text", dryv.property.string())

    @group.schema("Payload")
    class Payload(dryv.Schema):
        value = dryv.field(text)

    noop = group.operation(
        "Noop", dryv.operation().effects(reads=True, transaction=dryv.Participation.PARTICIPANT)
    )
    calls: list[str] = []

    def steps(tx: dryv.Transaction[Payload]) -> dryv.Result[Payload]:
        calls.append("build")
        tx.call("noop", noop)
        return dryv.result(Payload, dryv.bind(Payload.value, tx.input.field(Payload.value)))

    group.transaction("Run", input=Payload, output=Payload, steps=steps)
    assert calls == []
    app = dryv.app("deferred").groups(group)
    with pytest.raises(native_AuthoringError, match="unambiguous default"):
        app.snapshot()
    assert calls == []
    app.stores(Main)
    ir = compile_ir(app.snapshot())
    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery

    query = ir.queries["deferred.Run"]
    assert isinstance(query, TransactionQuery)
    assert query.store.ref == "#/stores/main" and query.isolation is None
    assert calls == ["build"]
    assert semantic_ir_digest(compile_ir(app.snapshot())) == semantic_ir_digest(ir)
    assert calls == ["build", "build"]


def test_registration_order_does_not_choose_a_default_store() -> None:
    group = dryv.group("order")
    group.operation("Read", dryv.operation().effects(reads=True))
    first = dryv.app("order").stores(Main).groups(group).stores(Audit, default=Main.main)
    second = dryv.app("order").groups(group).stores(Audit).stores(Main, default=Main.main)
    assert semantic_ir_digest(compile_ir(first.snapshot())) == semantic_ir_digest(
        compile_ir(second.snapshot())
    )
