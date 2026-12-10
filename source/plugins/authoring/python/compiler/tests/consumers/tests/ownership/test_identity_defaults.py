"""Identity selection is snapshot-local, explicit in IR, and independent of field ordering."""

from collections.abc import Callable
from typing import cast

import pytest
from dryv.author.app import App
from dryv.author.contracts import AuthorState, SchemaState
from dryv.author.group import Group
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.property import Property
from dryv.author.schema import Field, Schema
from dryv.author.schema import helpers as sh
from dryv.author.schema.role import ENTITY
from dryv.author.storage import Storage
from dryv.author.store import Store, Stores
from dryv.compiler.modules.lowering import compile_ir


class Database(Stores):
    main = Store("main")


def schema_state(state: AuthorState, name: str) -> SchemaState:
    return next(
        item.state
        for item in state.declarations
        if item.name == name and isinstance(item.state, SchemaState)
    )


def implicit(
    modifier: Callable[[Field[str]], object] = lambda field: field,
    *,
    underscore: bool = False,
    stored: bool = True,
    abstract: bool = False,
) -> App:
    group = Group("identity")
    uuid = group.property("Id", Property.string.uuid())
    # This is a test class-construction boundary; normal authored fields remain statically declared.
    members = {"_id" if underscore else "id": modifier(Field(uuid))}

    def facets(cls: type[Schema]) -> sh.Facets:
        return sh.Facets(storage=Storage("records") if stored else None)

    record = cast(
        type[Schema], type("Record", (Schema,), {**members, "facets": classmethod(facets)})
    )
    group.schema("Record", abstract=abstract, role=None if abstract else ENTITY)(record)
    return App("identity").groups(group).stores(Database)


@pytest.mark.parametrize("underscore", [False, True])
def test_existing_id_or_underscore_id_becomes_explicit_identity(underscore: bool) -> None:
    app = implicit(underscore=underscore)
    state = app.snapshot()
    record = schema_state(state, "Record")
    assert record.facets is not None and record.facets.storage is not None
    assert record.facets.storage.primary_key == ("_id" if underscore else "id",)
    field = record.fields["_id" if underscore else "id"]
    assert field.default is None and field.mutation is None
    ir = compile_ir(state)
    assert ir.applications["identity"].stores == []
    assert not ir.operations


INELIGIBLE: list[Callable[[Field[str]], object]] = [
    lambda field: field.optional(),
    lambda field: field.nullable(),
    lambda field: field.array(),
]


@pytest.mark.parametrize("modifier", INELIGIBLE)
def test_ineligible_candidates_do_not_get_an_identity(
    modifier: Callable[[Field[str]], object],
) -> None:
    record = schema_state(implicit(modifier).snapshot(), "Record")
    assert record.facets is not None and record.facets.storage is not None
    assert record.facets.storage.primary_key is None


@pytest.mark.parametrize("stored,abstract", [(False, False), (True, True)])
def test_defaults_do_not_create_storage_or_concretize_abstract_schemas(
    stored: bool, abstract: bool
) -> None:
    record = schema_state(implicit(stored=stored, abstract=abstract).snapshot(), "Record")
    if not stored:
        assert record.facets is None
    else:
        assert record.facets is not None and record.facets.storage is not None
        assert record.facets.storage.primary_key is None


def test_explicit_identity_wins_and_ambiguous_defaults_are_errors() -> None:
    group = Group("ambiguous")
    uuid = group.property("Id", Property.string.uuid())
    use_explicit = False

    @group.schema("Record", role=ENTITY)
    class Record(Schema):
        id = Field(uuid)
        _id = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            storage = Storage("records")
            return sh.Facets(storage=storage.identity(cls._id) if use_explicit else storage)

    app = App("ambiguous").groups(group).stores(Database)
    with pytest.raises(native_AuthoringError, match=r"ambiguous.*identity"):
        app.snapshot()
    use_explicit = True
    ir = compile_ir(app.snapshot())
    facets = ir.schemas["ambiguous.Record"].facets
    assert facets is not None and facets.storage is not None
    assert facets.storage.primary_key == ["_id"]


def test_inherited_identity_wins_and_hooks_run_once_per_snapshot() -> None:
    group = Group("inheritedidentity")
    uuid = group.property("Id", Property.string.uuid())
    calls: list[str] = []

    @group.schema("Base", abstract=True)
    class Base(Schema):
        key = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            calls.append("base")
            return sh.Facets(storage=Storage().identity(cls.key))

    @group.schema("Middle", abstract=True)
    class Middle(Base):
        id = Field(uuid)

    @group.schema("Leaf", role=ENTITY)
    class Leaf(Middle):
        _id = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            calls.append("leaf")
            return sh.Facets(storage=Storage("leaves"))

    app = App("inheritedidentity").groups(group).stores(Database)
    first = app.snapshot()
    assert calls == ["base", "leaf"]
    leaf = schema_state(first, "Leaf")
    assert leaf.facets is not None and leaf.facets.storage is not None
    assert leaf.facets.storage.primary_key is None
    compile_ir(first)
    app.snapshot()
    assert calls == ["base", "leaf", "base", "leaf"]


def test_author_rejects_the_sixty_fifth_level_without_poisoning_capture() -> None:
    group = Group("depth")
    parent: type[Schema] = Schema
    for index in range(64):
        created = cast(type[Schema], type(f"Level{index}", (parent,), {}))
        parent = group.schema(f"Level{index}", abstract=True)(created)
    app = App("depth").groups(group)
    assert compile_ir(app.snapshot())
    with pytest.raises(native_AuthoringError, match="64"):
        group.schema("TooDeep", abstract=True)(cast(type[Schema], type("TooDeep", (parent,), {})))
    assert len(app.snapshot().declarations) == 64


def test_inherited_candidate_is_selected_on_the_concrete_leaf_only() -> None:
    group = Group("inheriteddefault")
    uuid = group.property("Id", Property.string.uuid())

    @group.schema("Base", abstract=True)
    class Base(Schema):
        id = Field(uuid)

    @group.schema("Middle", abstract=True)
    class Middle(Base):
        value = Field(uuid)

    @group.schema("Leaf", role=ENTITY)
    class Leaf(Middle):
        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(storage=Storage("leaves"))

    state = App("inheriteddefault").groups(group).stores(Database).snapshot()
    assert schema_state(state, "Base").facets is None
    assert schema_state(state, "Middle").facets is None
    leaf = schema_state(state, "Leaf")
    assert leaf.facets is not None and leaf.facets.storage is not None
    assert leaf.facets.storage.primary_key == ("id",)
    assert leaf.fields == {}
    assert Leaf.id.owner is Leaf and Base.id.owner is Base
    compile_ir(state)


def test_one_eligible_candidate_and_one_ineligible_candidate_are_not_ambiguous() -> None:
    group = Group("eligible")
    uuid = group.property("Id", Property.string.uuid())

    @group.schema("Record", role=ENTITY)
    class Record(Schema):
        _id = Field(uuid)
        id = Field(uuid).nullable()

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(storage=Storage("records"))

    state = App("eligible").groups(group).stores(Database).snapshot()
    record = schema_state(state, "Record")
    assert record.facets is not None and record.facets.storage is not None
    assert record.facets.storage.primary_key == ("_id",)
    compile_ir(state)


def test_reused_facet_and_changing_configuration_do_not_retain_inferred_identity() -> None:
    group = Group("freshidentity")
    uuid = group.property("Id", Property.string.uuid())
    storage = Storage("records")
    enabled = True

    @group.schema("Record", role=ENTITY)
    class Record(Schema):
        id = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(storage=storage if enabled else None)

    app = App("first").groups(group).stores(Database)
    first = app.snapshot()
    assert storage.raw.to_state().primary_key is None
    enabled = False
    assert schema_state(app.snapshot(), "Record").facets is None
    enabled = True
    second = App("second").groups(group).stores(Database).snapshot()
    for state in (first, second):
        record = schema_state(state, "Record")
        assert record.facets is not None and record.facets.storage is not None
        assert record.facets.storage.primary_key == ("id",)
    assert storage.raw.to_state().primary_key is None


def test_same_rejects_non_relations_and_keeps_legacy_meaning_when_valid() -> None:
    from dryv.author.schema import Relation, relation
    from dryv.engine.modules.semantic.serialization import semantic_ir_digest

    group = Group("same")
    uuid = group.property("Id", Property.string.uuid())
    related = False
    old_spelling = False

    @group.schema("Record", role=ENTITY)
    class Record(Schema):
        id = Field(uuid)
        workspace = Field(uuid)
        parent = Field(uuid).nullable()

        @classmethod
        def facets(cls) -> sh.Facets:
            storage = Storage("records").unique(cls.id, cls.workspace)
            if old_spelling:
                return sh.Facets(
                    storage=storage.primary_key(cls.id).same_as(
                        "Workspace",
                        field=cls.parent,
                        match=(cls.workspace,),
                    )
                )
            return sh.Facets(
                storage=storage.same(
                    "Workspace",
                    through=cls.parent,
                    match=(cls.workspace,),
                )
            )

        @classmethod
        def relations(cls) -> tuple[Relation, ...]:
            return (relation(cls.parent, cls.id),) if related else ()

    app = App("same").groups(group).stores(Database)
    with pytest.raises(native_AuthoringError, match="declared self relation"):
        app.snapshot()
    related = True
    automatic = compile_ir(app.snapshot())
    old_spelling = True
    explicit = compile_ir(app.snapshot())
    assert semantic_ir_digest(automatic) == semantic_ir_digest(explicit)
    with pytest.raises(native_AuthoringError, match="at least one"):
        Storage("bad").same("Empty", through=Record.parent, match=())


def test_author_and_engine_use_the_same_inheritance_boundary() -> None:
    from dryv.author.modules.schema.fields import MAX_SCHEMA_INHERITANCE_DEPTH as author_depth
    from dryv.engine.modules.semantic.validation.definitions.inheritance import (
        MAX_SCHEMA_INHERITANCE_DEPTH as engine_depth,
    )

    assert author_depth == engine_depth == 64


def test_identity_default_and_deep_inheritance_match_explicit_typescript_ir() -> None:
    from dryv.engine.modules.semantic.serialization import semantic_ir_digest

    from tests.support.compilation import typescript_ir

    group = Group("identityparity")
    uuid = group.property("Id", Property.string.uuid())

    @group.schema("Base", abstract=True)
    class Base(Schema):
        id = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(storage=Storage().identity(cls.id))

    @group.schema("Middle", abstract=True)
    class Middle(Base):
        workspace_id = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(storage=Storage().unique(cls.id, cls.workspace_id))

    @group.schema("Leaf", role=ENTITY)
    class Leaf(Middle):
        label = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(storage=Storage("leaves"))

    @group.schema("Automatic", role=ENTITY)
    class Automatic(Schema):
        _id = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(storage=Storage("automatic"))

    ir = compile_ir(App("identityparity").groups(group).stores(Database).snapshot())
    assert semantic_ir_digest(ir) == semantic_ir_digest(
        typescript_ir("python-authoring-identity.ts")
    )


def test_collaboration_uses_three_registered_levels_and_preserves_derived_context() -> None:
    from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
        effective_primary_key,
    )

    from collaboration.models import Task
    from collaboration.task_base import TaskBase
    from collaboration.workspace_task import WorkspaceTask
    from tests.support.compilation import capture

    ir = capture()
    task = ir.schemas["collaboration.Task"]
    middle = ir.schemas["collaboration.WorkspaceTask"]
    assert task.extends is not None and task.extends.ref == "#/schemas/collaboration.WorkspaceTask"
    assert middle.extends is not None and middle.extends.ref == "#/schemas/collaboration.TaskBase"
    assert "id" not in task.fields and "workspace_id" not in task.fields
    assert set(middle.fields) == {"workspace_id"}
    assert effective_primary_key(ir, "collaboration.Task") == ("id",)
    assert Task.id.owner is Task and WorkspaceTask.id.owner is WorkspaceTask
    assert TaskBase.id.owner is TaskBase
