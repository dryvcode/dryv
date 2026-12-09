"""Behavioral and semantic checks for the proposed source API."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.behavior.behavior import body as native_body
from dryv.author.modules.behavior.behavior import http as native_http
from dryv.author.modules.behavior.behavior import operation as native_operation
from dryv.author.modules.behavior.behavior import respond as native_respond
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.composition.composition import store as native_store
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.persistence.transaction import Transaction
from dryv.author.modules.persistence.transaction_values import Scope
from dryv.author.modules.persistence.transactions import TransactionBuilder
from dryv.author.modules.schema.fields import schema_ref
from dryv.author.modules.schema.schemas import field as native_field
from dryv.author.modules.schema.schemas import projection as native_projection
from dryv.author.modules.schema.schemas import schema as native_schema
from dryv.author.modules.schema.schemas import storage as native_storage
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.authoring.ingestion import AuthoringIngestionManager
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from collaboration.behavior import MoveTask
from collaboration.models import MoveTaskInput, ParentChange, Task, TaskKey, User
from collaboration.values import Title


class Main(dryv.Stores):
    main = dryv.store("main")


ROOT = Path(__file__).resolve().parents[1]
REPO = next(
    parent for parent in Path(__file__).resolve().parents if (parent / "source/engine").is_dir()
)


def capture() -> DryvIR:
    captured = capture_author_entrypoint(str(ROOT / "author.py"), python_executable=sys.executable)
    return compile_ir(captured.state)


def test_real_compiler_and_engine() -> None:
    ir = capture()
    assert validate_runtime_ir(ir).valid
    task = ir.schemas["collaboration.Task"]
    assert task.fields["parent_id"].nullable
    assert task.fields["parent_id"].relation is not None
    assert task.fields["parent_id"].relation.target.ref == "#/schemas/collaboration.Task"
    assert task.facets is not None and task.facets.storage is not None
    assert task.facets.storage.constraints is not None
    assert [c.kind for c in task.facets.storage.constraints] == ["same-as", "references", "acyclic"]
    assert ir.schemas["collaboration.TaskSummary"].projection is not None
    tx = ir.queries["collaboration.MoveTaskPlan"]
    assert isinstance(tx, TransactionQuery)
    assert tx.isolation == "serializable"
    assert [step.kind for step in tx.steps] == ["require", "call"]
    assert tx.steps[1].input.fields["parent_id"].path == ["new_parent_id"]
    operation = ir.operations["collaboration.MoveTask"]
    assert operation.facets.http is not None
    assert operation.facets.http.inputs[0].port.field is None


def test_compilation_is_repeatable_and_independent_of_declaration_order() -> None:
    captured = capture_author_entrypoint(str(ROOT / "author.py"), python_executable=sys.executable)
    digest = semantic_ir_digest(compile_ir(captured.state))
    assert semantic_ir_digest(capture()) == digest
    reversed_state = replace(
        captured.state, declarations=tuple(reversed(captured.state.declarations))
    )
    assert semantic_ir_digest(compile_ir(reversed_state)) == digest


def test_origins_point_at_user_source() -> None:
    captured = capture_author_entrypoint(str(ROOT / "author.py"), python_executable=sys.executable)
    for item in captured.state.declarations:
        assert item.origin is not None, item.name
        assert Path(item.origin.path).parent.name == "collaboration", item.name
        assert item.origin.line is not None and item.origin.line > 0
    assert captured.state.groups[0].origin is not None
    assert captured.state.groups[0].origin.path.endswith("collaboration/values.py")


def test_field_templates_copy_metadata_and_cannot_be_shared_between_classes() -> None:
    base = dryv.field(Title)
    optional = base.optional()
    assert optional.spec.to_state().optional
    assert base.spec.to_state().optional is None
    shared = dryv.field(Title)

    class First(dryv.Schema):
        name = shared

    with pytest.raises((RuntimeError, native_AuthoringError), match=r"reused|__set_name__"):

        class _Second(dryv.Schema):
            name = shared

        assert _Second.name.owner is _Second

    assert First.name.owner is First


def test_schema_classes_are_not_runtime_records() -> None:
    with pytest.raises(TypeError, match="not runtime records"):
        Task()


def test_registration_collisions_and_unregistered_references_fail() -> None:
    group = dryv.group("collision")
    group.property("Title", dryv.property.string())
    with pytest.raises(native_AuthoringError, match="duplicate"):
        group.property("Title", dryv.property.string())

    class Unregistered(dryv.Schema):
        title = dryv.field(Title)

    with pytest.raises(native_AuthoringError, match="not been registered"):
        schema_ref(Unregistered)
    with pytest.raises(native_AuthoringError, match="already registered"):
        group.schema("TaskAgain")(Task)


def test_configuration_and_input_fields_check_schema_ownership() -> None:
    with pytest.raises(native_AuthoringError, match="same schema"):
        dryv.storage("bad", store=Main.main).primary_key(Task.id, User.id)
    group = dryv.group("wrong-facet")

    @group.schema("WrongFacet")
    class WrongFacet(dryv.Schema):
        title = dryv.field(Title)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.storage("bad", store=Main.main).primary_key(User.id),
            )

    assert WrongFacet.title.owner is WrongFacet
    with pytest.raises(native_AuthoringError, match="different schema"):
        dryv.app("bad").groups(group).snapshot()
    with pytest.raises(native_AuthoringError, match="different schema"):
        MoveTask.input.field(Task.id)


def test_symbolic_values_cannot_escape_their_transaction_or_drive_python_if() -> None:
    tx = Transaction(TransactionBuilder(), MoveTaskInput, Scope())
    value = tx.input.field(MoveTaskInput.task_id)
    with pytest.raises(TypeError, match="Python control flow"):
        bool(value)
    tx.scope.active = False
    with pytest.raises(native_AuthoringError, match="escaped"):
        tx.input.field(MoveTaskInput.task_id)


def test_transaction_bindings_require_the_right_owner_scope_and_complete_input() -> None:
    from collaboration.behavior import ChangeTaskParent

    tx = Transaction(TransactionBuilder(), MoveTaskInput, Scope())
    with pytest.raises(native_AuthoringError, match="Missing bindings"):
        tx.call("missing", ChangeTaskParent)
    with pytest.raises(native_AuthoringError, match="different schema"):
        tx.call(
            "wrong", ChangeTaskParent, dryv.bind(TaskKey.id, tx.input.field(MoveTaskInput.task_id))
        )
    foreign = Transaction(TransactionBuilder(), MoveTaskInput, Scope())
    with pytest.raises(native_AuthoringError, match="escaped"):
        tx.call(
            "foreign",
            ChangeTaskParent,
            dryv.bind(ParentChange.task_id, foreign.input.field(MoveTaskInput.task_id)),
        )


def test_engine_rejects_unknown_parent_fields() -> None:
    ir = capture()
    task = ir.schemas["collaboration.Task"]
    assert task.fields["parent_id"].relation is not None
    parent = task.fields["parent_id"]
    assert parent.relation is not None
    task.fields["parent_id"] = parent.model_copy(
        update={
            "relation": parent.relation.model_copy(
                update={
                    "target": parent.relation.target.model_copy(update={"field": "nonexistent"})
                }
            )
        }
    )
    checked = validate_runtime_ir(ir)
    assert not checked.valid
    assert any("nonexistent" in str(diagnostic) for diagnostic in checked.diagnostics)


def test_preview_current_python_and_typescript_produce_equivalent_ir() -> None:
    domain = dryv.group("parity")
    identifier = domain.property("Id", dryv.property.string.uuid())
    title_property = domain.property("Title", dryv.property.string(min_length=1, max_length=200))

    @domain.schema("Note", role=dryv.SchemaRole.ENTITY)
    class Note(dryv.Schema):
        id = dryv.field(identifier).system()
        title = dryv.field(title_property).default("Untitled")
        parent_id = dryv.field(identifier).nullable()

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.storage("notes", store=Main.main).primary_key(cls.id),
            )

    @domain.projection("Summary", source=Note, purpose=dryv.ProjectionPurpose.READ)
    class Summary(dryv.Schema):
        label = dryv.project_field(Note.title)

    preview = compile_ir(dryv.app("parity").groups(domain).stores(Main).snapshot())
    legacy = native_dryv.group("parity").facets(storage_store="main")
    values = legacy.properties(
        {"Id": native_prop.string.uuid(), "Title": native_prop.string().length(min=1, max=200)}
    )
    models = legacy.schemas(
        {
            "Note": native_schema(
                {
                    "id": native_field(values.Id).system(),
                    "title": native_field(values.Title).default("Untitled"),
                    "parent_id": native_field(values.Id).nullable(),
                }
            )
            .role("entity")
            .facets(storage=native_storage("notes").store("main").primary_key("id"))
        }
    )
    legacy.schemas(
        {
            "Summary": native_schema({}).projection(
                native_projection(models.Note).read().pick("title").rename({"title": "label"})
            )
        }
    )
    baseline = compile_ir(
        native_dryv.app("parity").groups(legacy).stores({"main": native_store()}).snapshot()
    )
    assert semantic_ir_digest(preview) == semantic_ir_digest(baseline)
    assert semantic_ir_digest(preview) == semantic_ir_digest(
        typescript_ir("python-authoring-preview.ts")
    )


def typescript_ir(fixture: str) -> DryvIR:
    compiler = REPO / "source/plugins/authoring/typescript/compiler/bin/dryv-ts.ts"
    session = "python-design-parity"
    request = {
        "type": "compile-request",
        "session_id": session,
        "entrypoint": str(
            Path(fixture)
            if Path(fixture).is_absolute()
            else compiler.parent.parent / f"tests/fixtures/{fixture}"
        ),
        "protocol_versions": ["dryv.authoring/v1alpha1"],
        "runtime_ir_versions": ["dryv.ir/v1alpha1"],
        "batch_size": 64,
    }
    completed = subprocess.run(
        ["bun", str(compiler), "stdio"],
        cwd=compiler.parent.parent,
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    manager = AuthoringIngestionManager()
    for frame in completed.stdout.splitlines():
        if frame.strip():
            manager.ingest_frame(session, "build", frame)
    typescript = manager.finalize(session, "build").document
    return typescript


def test_schema_hooks_resolve_forward_references_at_snapshot_and_remain_stable() -> None:
    group = dryv.group("forward")
    text = group.property("Text", dryv.property.string())
    calls: list[str] = []

    @group.schema("First", role=dryv.SchemaRole.ENTITY)
    class First(dryv.Schema):
        id = dryv.field(text)
        peer_id = dryv.field(text).nullable()

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            calls.append("first")
            return dryv.SchemaFacets(
                storage=dryv.storage("first", store=Main.main).primary_key(cls.id),
            )

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (dryv.relation(cls.peer_id, Later.id),)

    assert calls == []

    @group.schema("Later", role=dryv.SchemaRole.ENTITY)
    class Later(dryv.Schema):
        id = dryv.field(text)
        peer_id = dryv.field(text).nullable()

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            calls.append("later")
            return dryv.SchemaFacets(
                storage=dryv.storage("later", store=Main.main).primary_key(cls.id),
            )

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (dryv.relation(cls.peer_id, First.id),)

    app = dryv.app("forward").groups(group).stores(Main)
    before = compile_ir(app.snapshot())
    assert calls == ["first", "later"]
    assert before.schemas["forward.First"].role == "entity"
    assert semantic_ir_digest(compile_ir(app.snapshot())) == semantic_ir_digest(before)
    assert calls == ["first", "later", "first", "later"]
    relation = before.schemas["forward.First"].fields["peer_id"].relation
    assert relation is not None and relation.target.ref == "#/schemas/forward.Later"


def test_schemas_without_facets_do_not_gain_storage() -> None:
    captured = capture()
    assert captured.schemas["collaboration.MoveTaskInput"].facets is None
    assert captured.schemas["collaboration.TaskKey"].facets is None
    assert Task.facets().storage is not None


def test_storage_facet_requires_an_explicit_entity_role_for_store_placement() -> None:
    from dryv.compiler.modules.lowering import AuthoringValidationError

    group = dryv.group("explicit-role")
    text = group.property("Text", dryv.property.string())

    @group.schema("Stored")
    class Stored(dryv.Schema):
        id = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.storage("stored", store=Main.main).primary_key(cls.id),
            )

    assert Stored.id.owner is Stored
    app = dryv.app("explicit-role").groups(group).stores(Main)
    with pytest.raises(AuthoringValidationError, match=r"ir\.store\.entity_required"):
        compile_ir(app.snapshot())


def test_hardened_api_matches_independent_python_and_typescript_declarations() -> None:
    domain = dryv.group("hardening")
    text = domain.property("Text", dryv.property.string())

    @domain.schema("Base", abstract=True)
    class Base(dryv.Schema):
        id = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.storage().primary_key(cls.id))

    @domain.schema("Concrete", role=dryv.SchemaRole.ENTITY)
    class Concrete(Base):
        title = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.storage("concrete", store=Main.main))

    @domain.schema("Payload")
    class Payload(dryv.Schema):
        value = dryv.field(text)

    assert Concrete.id.owner is Concrete
    neither = domain.operation("Neither", dryv.operation())
    input_only = domain.operation("InputOnly", dryv.operation(input=Payload))
    output_only = domain.operation("OutputOnly", dryv.operation(output=Payload))
    effects = domain.operation("DefaultEffects", dryv.operation().effects(writes=(Main.main,)))
    echo = dryv.operation(input=Payload, output=Payload).effects(
        reads=(Main.main,), writes=(Main.main,), transaction=dryv.Participation.PARTICIPANT
    )
    echo.facets(
        dryv.OperationFacets(
            http=dryv.http.post("/echo")
            .input(echo.input, dryv.body())
            .output(echo.output, dryv.respond(201))
        )
    )
    domain.feature("Endpoint").operation("Echo", echo)
    preview = compile_ir(
        dryv.app("hardening")
        .groups(domain)
        .stores(Main)
        .provides(echo, neither, input_only, output_only, effects)
        .access_store(Main.main, write=True)
        .snapshot()
    )

    legacy = native_dryv.group("hardening").facets(storage_store="main")
    properties = legacy.properties({"Text": native_prop.string()})
    base = legacy.schemas(
        {
            "Base": native_schema({"id": native_field(properties.Text)})
            .abstract()
            .facets(storage=native_storage().primary_key("id"))
        }
    )
    models = legacy.schemas(
        {
            "Concrete": native_schema({"title": native_field(properties.Text)})
            .extends(base.Base)
            .role("entity")
            .facets(storage=native_storage("concrete").store("main")),
            "Payload": native_schema({"value": native_field(properties.Text)}),
        }
    )
    operations = legacy.operations(
        {
            "Neither": native_operation(),
            "InputOnly": native_operation().inputs(models.Payload),
            "OutputOnly": native_operation().outputs(models.Payload),
            "DefaultEffects": native_operation().effects(writes=("main",)),
        }
    )
    legacy_echo = (
        native_operation()
        .inputs(models.Payload)
        .outputs(models.Payload)
        .effects(reads=("main",), writes=("main",), transaction="participant")
    )
    legacy_echo.facets(
        http=native_http("POST", "/echo")
        .input(legacy_echo.input(0), native_body())
        .output(legacy_echo.output(0), native_respond(201))
    )
    echo_ref = legacy.feature("Endpoint").operation("Echo", legacy_echo)
    baseline = compile_ir(
        native_dryv.app("hardening")
        .groups(legacy)
        .stores({"main": native_store()})
        .provides(
            echo_ref,
            operations.Neither,
            operations.InputOnly,
            operations.OutputOnly,
            operations.DefaultEffects,
        )
        .access_store("main", write=True)
        .snapshot()
    )
    digest = semantic_ir_digest(preview)
    assert digest == semantic_ir_digest(baseline)
    assert digest == semantic_ir_digest(typescript_ir("python-authoring-hardening.ts"))
