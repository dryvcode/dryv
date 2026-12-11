"""Workspace integrity must reach independent Engine joins and foreign-key planning."""

import pytest
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.composition.composition import store as native_store
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.author.modules.schema.schemas import storage as native_storage
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.queries import QueryRelation
from dryv.engine.contracts.semantic.foundation.refs import SchemaFieldRef
from dryv.engine.modules.generation.migrations import storage_snapshot
from dryv.engine.modules.generation.persistence.planning import path_plan
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    effective_storage_indexes,
)

from tests.support.compilation import capture


@pytest.mark.parametrize(
    ("schema", "field", "target"),
    [
        ("TaskDependency", "task_id", "Task"),
        ("TaskDependency", "prerequisite_id", "Task"),
        ("Task", "assignee_id", "Membership"),
    ],
)
def test_cross_schema_relations_plan_workspace_join(schema: str, field: str, target: str) -> None:
    ir = capture()
    owner = f"collaboration.{schema}"
    steps = path_plan(
        ir,
        owner,
        [
            QueryRelation(
                field=SchemaFieldRef(ref=f"#/schemas/{owner}", field=field), direction="forward"
            )
        ],
    )
    assert steps[0].target == f"#/schemas/collaboration.{target}"
    assert steps[0].nullable is (field == "assignee_id")
    assert [(item.source_field, item.target_field) for item in steps[0].matches] == [
        ("workspace_id", "workspace_id")
    ]


def reference_migration_target(ir: DryvIR) -> DryvIR:
    """Give the reference-only check physical namespaces; acyclic SQL is unsupported separately."""
    schemas = dict(ir.schemas)
    for name, schema in schemas.items():
        if schema.facets is None or schema.facets.storage is None:
            continue
        storage = schema.facets.storage.model_copy(
            update={
                "namespace": "collaboration",
                "constraints": [
                    item
                    for item in schema.facets.storage.constraints or []
                    if item.kind != "acyclic"
                ],
            }
        )
        schemas[name] = schema.model_copy(
            update={"facets": schema.facets.model_copy(update={"storage": storage})}
        )
    return ir.model_copy(update={"schemas": schemas})


def test_composite_foreign_keys_target_the_correct_tables() -> None:
    ir = reference_migration_target(capture())
    assert validate_runtime_ir(ir).valid
    for name in ("Task", "Membership"):
        facet = ir.schemas[f"collaboration.{name}"].facets
        assert facet is not None and facet.storage is not None
        assert any(
            index.unique and index.fields == ["id", "workspace_id"]
            for index in effective_storage_indexes(ir, f"collaboration.{name}")
        )
    snapshot = storage_snapshot(ir, "main")
    tables = {table.name: table for table in snapshot.tables}
    dependencies = tables["task_dependencies"].foreign_keys
    for field in ("task_id", "prerequisite_id"):
        keys = [item for item in dependencies if item.columns == [field, "workspace_id"]]
        assert len(keys) == 1
        assert keys[0].target_table == "tasks"
        assert keys[0].target_columns == ["id", "workspace_id"]
    assignee = [
        item
        for item in tables["tasks"].foreign_keys
        if item.columns == ["assignee_id", "workspace_id"]
    ]
    assert len(assignee) == 1
    assert assignee[0].target_table == "memberships"
    assert assignee[0].target_columns == ["id", "workspace_id"]
    for name in ("tasks", "memberships"):
        assert any(
            index.unique and index.columns == ["id", "workspace_id"]
            for index in tables[name].indexes
        )


def test_cross_schema_same_as_is_rejected_during_capture() -> None:
    from dryv.author.app import App
    from dryv.author.group import Group
    from dryv.author.property import Property
    from dryv.author.schema import Field, Schema, relation
    from dryv.author.schema import helpers as sh
    from dryv.author.storage import Storage

    group = Group("invalidsameas")
    text = group.property("Text", Property.string())

    @group.schema("Target")
    class Target(Schema):
        id = Field(text)

    @group.schema("Source")
    class Source(Schema):
        target_id = Field(text)
        workspace_id = Field(text)

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(
                storage=Storage("source").same_as(
                    "Wrong", field=cls.target_id, match=(cls.workspace_id,)
                )
            )

        @classmethod
        def relations(cls) -> tuple[sh.Relation, ...]:
            return (relation(cls.target_id, Target.id),)

    with pytest.raises(native_AuthoringError, match="use references for cross-schema targets"):
        App("invalid").groups(group).snapshot()
    assert Source.target_id.owner is Source


def test_reference_field_tuple_ownership_arity_and_duplicates() -> None:

    from dryv.author.storage import Storage

    from collaboration.models import Membership, Task, TaskDependency

    with pytest.raises(native_AuthoringError, match="equal, non-empty"):
        Storage("bad").references("Empty", fields=(), target=())
    with pytest.raises(native_AuthoringError, match="equal, non-empty"):
        Storage("bad").references(
            "Arity", fields=(TaskDependency.task_id,), target=(Task.id, Task.workspace_id)
        )
    with pytest.raises(native_AuthoringError, match="one schema"):
        Storage("bad").references(
            "TargetOwner",
            fields=(TaskDependency.task_id, TaskDependency.workspace_id),
            target=(Task.id, Membership.workspace_id),
        )
    with pytest.raises(native_AuthoringError, match="same schema"):
        Storage("bad").references(
            "SourceOwner",
            fields=(TaskDependency.task_id, Membership.workspace_id),
            target=(Task.id, Task.workspace_id),
        )
    with pytest.raises(native_AuthoringError, match="duplicate"):
        Storage("bad").references(
            "Duplicate",
            fields=(TaskDependency.task_id, TaskDependency.task_id),
            target=(Task.id, Task.workspace_id),
        )


def test_reference_handles_match_independent_existing_python_and_typescript_declarations() -> None:
    from dryv.author.app import App
    from dryv.author.group import Group
    from dryv.author.property import Property
    from dryv.author.schema import Field, Schema, relation
    from dryv.author.schema import helpers as sh
    from dryv.author.schema.role import ENTITY
    from dryv.author.storage import Storage
    from dryv.author.store import Store, Stores
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.serialization import semantic_ir_digest

    from tests.support.compilation import typescript_ir

    group = Group("references")
    uuid = group.property("Id", Property.string.uuid())

    class Database(Stores):
        main = Store("main")

    @group.schema("Target", role=ENTITY)
    class Target(Schema):
        id = Field(uuid)
        workspace_id = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(
                storage=Storage("target").primary_key(cls.id).unique(cls.id, cls.workspace_id)
            )

    @group.schema("Source", role=ENTITY)
    class Source(Schema):
        id = Field(uuid)
        workspace_id = Field(uuid)
        target_id = Field(uuid).nullable()

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(
                storage=Storage("source")
                .primary_key(cls.id)
                .references(
                    "TargetWorkspace",
                    fields=(cls.target_id, cls.workspace_id),
                    target=(Target.id, Target.workspace_id),
                )
            )

        @classmethod
        def relations(cls) -> tuple[sh.Relation, ...]:
            return (relation(cls.target_id, Target.id),)

    preview = compile_ir(App("references").groups(group).stores(Database).snapshot())
    legacy = native_dryv.group("references").facets(storage_store="main")
    values = legacy.properties({"Id": native_prop.string.uuid()})
    targets = legacy.schemas(
        {
            "Target": native_schema(
                {
                    "id": native_field(values.Id),
                    "workspace_id": native_field(values.Id),
                }
            )
            .role("entity")
            .facets(
                storage=native_storage("target")
                .primary_key("id")
                .indexes({"fields": ("id", "workspace_id"), "unique": True})
            )
        }
    )
    legacy.schemas(
        {
            "Source": native_schema(
                {
                    "id": native_field(values.Id),
                    "workspace_id": native_field(values.Id),
                    "target_id": native_field(values.Id)
                    .nullable()
                    .relation(target=lambda: targets.Target.field("id"), cardinality="many-to-one"),
                }
            )
            .role("entity")
            .facets(
                storage=native_storage("source")
                .primary_key("id")
                .references(
                    "TargetWorkspace",
                    fields=("target_id", "workspace_id"),
                    target=targets.Target,
                    target_fields=("id", "workspace_id"),
                )
            )
        }
    )
    independent_python = compile_ir(
        native_dryv.app("references").groups(legacy).stores({"main": native_store()}).snapshot()
    )
    digest = semantic_ir_digest(preview)
    assert digest == semantic_ir_digest(independent_python)
    assert digest == semantic_ir_digest(typescript_ir("python-authoring-references.ts"))


def test_reference_target_must_be_reachable_and_failed_capture_can_be_retried() -> None:
    from dryv.author.app import App
    from dryv.author.group import Group
    from dryv.author.property import Property
    from dryv.author.schema import Field, Schema
    from dryv.author.schema import helpers as sh
    from dryv.author.storage import Storage

    from collaboration.models import Task
    from collaboration.stores import CollaborationStores
    from collaboration.values import collaboration

    group = Group("referenceowner")
    uuid = group.property("Id", Property.string.uuid())

    @group.schema("Source")
    class Source(Schema):
        task_id = Field(uuid)

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(
                storage=Storage("source").references(
                    "ExternalTask",
                    fields=(cls.task_id,),
                    target=(Task.id,),
                )
            )

    app = App("referenceowner").groups(group).stores(CollaborationStores)
    with pytest.raises(native_AuthoringError, match="schema registration is not reachable"):
        app.snapshot()
    app.groups(collaboration)
    assert app.snapshot().declarations
    assert Source.task_id.source is None


def test_relation_based_references_are_equivalent_and_snapshot_local() -> None:
    from dryv.author import dryv
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.serialization import semantic_ir_digest

    group = dryv.group("through")
    value = group.property("Text", dryv.property.string())

    class Database(dryv.Stores):
        main = dryv.store("main")

    @group.schema("Target", role=dryv.SchemaRole.ENTITY)
    class Target(dryv.Schema):
        id = dryv.field(value)
        workspace = dryv.field(value)
        region = dryv.field(value)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.storage("target").unique(cls.id, cls.workspace, cls.region)
            )

    @group.schema("Base", abstract=True)
    class Base(dryv.Schema):
        target = dryv.field(value)

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (dryv.relation(cls.target, Target.id),)

    explicit = False
    enabled = True

    @group.schema("Source", role=dryv.SchemaRole.ENTITY)
    class Source(Base):
        id = dryv.field(value)
        workspace = dryv.field(value)
        region = dryv.field(value)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            storage = dryv.storage("source")
            if enabled:
                if explicit:
                    storage.references(
                        "Scoped",
                        fields=(cls.target, cls.workspace, cls.region),
                        target=(Target.id, Target.workspace, Target.region),
                    )
                else:
                    storage.references(
                        "Scoped",
                        through=cls.target,
                        match=(
                            (cls.workspace, Target.workspace),
                            (cls.region, Target.region),
                        ),
                    )
            return dryv.SchemaFacets(storage=storage)

    app = dryv.app("through").groups(group).stores(Database)
    first = compile_ir(app.snapshot())
    assert validate_runtime_ir(first).valid
    explicit = True
    assert semantic_ir_digest(first) == semantic_ir_digest(compile_ir(app.snapshot()))
    enabled = False
    without = compile_ir(app.snapshot()).schemas["through.Source"].facets
    assert without is not None and without.storage is not None
    assert not without.storage.constraints
    enabled = True
    explicit = False
    assert semantic_ir_digest(first) == semantic_ir_digest(compile_ir(app.snapshot()))
    assert Source.target.owner is Source


def test_relation_based_reference_diagnostics_and_retry() -> None:
    from dryv.author import dryv

    group = dryv.group("througherrors")
    value = group.property("Text", dryv.property.string())

    @group.schema("Target", role=dryv.SchemaRole.ENTITY)
    class Target(dryv.Schema):
        id = dryv.field(value)
        workspace = dryv.field(value)

    related = False
    wrong_target = False
    duplicate = False
    collision = False
    shared = dryv.storage("source")

    @group.schema("Source")
    class Source(dryv.Schema):
        id = dryv.field(value)
        target = dryv.field(value)
        workspace = dryv.field(value)

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (dryv.relation(cls.target, Target.id),) if related else ()

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            # Fresh builder each time; shared builder checked separately below.
            storage = dryv.storage("source").references(
                "Scoped",
                through=cls.target,
                match=(
                    cls.target if duplicate else cls.workspace,
                    cls.workspace if wrong_target else Target.workspace,
                ),
            )
            if collision:
                storage.references("Scoped", fields=(cls.target,), target=(Target.id,))
            return dryv.SchemaFacets(storage=storage)

    app = dryv.app("througherrors").groups(group)
    with pytest.raises(native_AuthoringError, match="declared relation"):
        app.snapshot()
    related = True
    wrong_target = True
    with pytest.raises(native_AuthoringError, match="relation target"):
        app.snapshot()
    wrong_target = False
    duplicate = True
    with pytest.raises(native_AuthoringError, match="duplicate fields"):
        app.snapshot()
    duplicate = False
    collision = True
    with pytest.raises(native_AuthoringError, match="Duplicate storage constraint"):
        app.snapshot()
    collision = False
    app.snapshot()
    shared.references("Scoped", through=Source.target, match=(Source.workspace, Target.workspace))
    assert not shared.raw.to_state().constraints
    assert len(shared.pending) == 1
