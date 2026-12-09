"""Independent regression checks for semantic defaults and snapshot isolation."""

import pytest
from dryv.author import dryv
from dryv.author.modules.behavior.behavior import operation as native_operation
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.schema.fields import declaration


class Main(dryv.Stores):
    main = dryv.store("main")


def test_effects_do_not_imply_transaction_participation() -> None:
    group = dryv.group("effects")
    text = group.property("Text", dryv.property.string())

    @group.schema("Payload")
    class Payload(dryv.Schema):
        value = dryv.field(text)

    operation = dryv.operation(input=Payload, output=Payload).effects(writes=(Main.main,))
    from dryv.author.contracts import OperationState

    group.operation("Write", operation)
    snapshot = dryv.app("effects").groups(group).stores(Main).snapshot()
    state = next(item.state for item in snapshot.declarations if item.kind == "operation")
    assert isinstance(state, OperationState)
    assert state.effects == native_operation().effects(writes=("main",)).to_state().effects


def test_collection_does_not_execute_schema_hooks() -> None:
    group = dryv.group("collection")
    text = group.property("Text", dryv.property.string())
    calls: list[str] = []

    @group.schema("Payload")
    class Payload(dryv.Schema):
        value = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            calls.append("facets")
            return dryv.SchemaFacets()

    group.raw.entries()
    assert calls == []
    assert declaration(Payload).to_state().facets is None


def test_snapshots_do_not_retain_absent_facets() -> None:
    group = dryv.group("absence")
    text = group.property("Text", dryv.property.string())
    enabled = True

    @group.schema("Payload", role=dryv.SchemaRole.ENTITY)
    class Payload(dryv.Schema):
        id = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.storage("payload", store=Main.main).primary_key(cls.id)
                if enabled
                else None
            )

    app = dryv.app("absence").groups(group).stores(Main)
    first = app.snapshot()
    enabled = False
    second = app.snapshot()
    first_schema = next(item.state for item in first.declarations if item.kind == "schema")
    second_schema = next(item.state for item in second.declarations if item.kind == "schema")
    assert first_schema != second_schema
    assert declaration(Payload).to_state().facets is None


def test_changed_relations_and_failed_capture_do_not_mutate_registered_fields() -> None:
    import pytest
    from dryv.author.contracts import SchemaState

    group = dryv.group("relations")
    text = group.property("Text", dryv.property.string())
    enabled = True
    broken = False

    @group.schema("Node")
    class Node(dryv.Schema):
        id = dryv.field(text)
        parent = dryv.field(text).nullable()

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            if broken:
                raise native_AuthoringError("broken hook")
            return (dryv.relation(cls.parent, cls.id),) if enabled else ()

    app = dryv.app("relations").groups(group)
    first = app.snapshot()
    first_schema = next(item.state for item in first.declarations if item.kind == "schema")
    assert isinstance(first_schema, SchemaState)
    assert first_schema.fields["parent"].relation is not None
    broken = True
    with pytest.raises(native_AuthoringError, match="broken hook"):
        app.snapshot()
    broken = False
    enabled = False
    second = app.snapshot()
    second_schema = next(item.state for item in second.declarations if item.kind == "schema")
    assert isinstance(second_schema, SchemaState)
    assert second_schema.fields["parent"].relation is None
    assert Node.parent.spec.to_state().relation is None
    assert first_schema.fields["parent"].relation is not None


def test_apps_require_explicit_cross_group_composition_and_allow_recovery() -> None:
    import pytest
    from dryv.compiler.modules.lowering import compile_ir

    shared = dryv.group("shared")
    text = shared.property("Text", dryv.property.string())
    domain = dryv.group("domain")

    @domain.schema("Payload")
    class Payload(dryv.Schema):
        value = dryv.field(text)

    app = dryv.app("isolation").groups(domain)
    with pytest.raises(native_AuthoringError, match="not reachable"):
        app.snapshot()
    assert "domain.Payload" in compile_ir(app.groups(shared).snapshot()).schemas
    isolated = dryv.group("domain")
    local_text = isolated.property("Text", dryv.property.string())

    @isolated.schema("Payload")
    class IsolatedPayload(dryv.Schema):
        value = dryv.field(local_text)

    assert declaration(Payload).identity is not declaration(IsolatedPayload).identity
    assert set(compile_ir(dryv.app("independent").groups(isolated).snapshot()).schemas) == {
        "domain.Payload"
    }


def test_inherited_fields_keep_local_ir_and_bind_to_the_derived_schema() -> None:
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    group = dryv.group("inheritance")
    text = group.property("Text", dryv.property.string())
    calls: list[str] = []

    @group.schema("Base", abstract=True)
    class Base(dryv.Schema):
        id = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            calls.append("base")
            return dryv.SchemaFacets(storage=dryv.storage().primary_key(cls.id))

    @group.schema("Concrete", role=dryv.SchemaRole.ENTITY)
    class Concrete(Base):
        title = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            calls.append("concrete")
            return dryv.SchemaFacets(storage=dryv.storage("concrete", store=Main.main))

    assert Concrete.id.owner is Concrete
    assert Base.id.owner is Base
    assert Concrete.id.reference().schema == declaration(Concrete).ref()
    app = dryv.app("inheritance").groups(group).stores(Main)
    ir = compile_ir(app.snapshot())
    assert validate_runtime_ir(ir).valid
    assert set(ir.schemas["inheritance.Concrete"].fields) == {"title"}
    assert calls == ["base", "concrete"]
    assert ir.schemas["inheritance.Concrete"].extends is not None


def test_inherited_hooks_are_not_replayed_for_children() -> None:
    group = dryv.group("localhooks")
    text = group.property("Text", dryv.property.string())
    calls: list[type[dryv.Schema]] = []

    @group.schema("Base", abstract=True)
    class Base(dryv.Schema):
        id = dryv.field(text)

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            calls.append(cls)
            return ()

    @group.schema("Child", abstract=True)
    class Child(Base):
        pass

    dryv.app("localhooks").groups(group).snapshot()
    assert calls == [Base]
    assert Child.id.owner is Child


def test_inheritance_rejects_overrides_multiple_parents_and_unregistered_parents() -> None:
    import pytest

    group = dryv.group("invalidinheritance")
    text = group.property("Text", dryv.property.string())

    @group.schema("Base", abstract=True)
    class Base(dryv.Schema):
        id = dryv.field(text)

    with pytest.raises(native_AuthoringError, match="cannot be redefined"):

        @group.schema("Override")
        class Override(Base):
            id = dryv.field(text)

        assert Override.id.owner is Override

    class Unregistered(dryv.Schema):
        value = dryv.field(text)

    with pytest.raises(native_AuthoringError, match="not been registered"):

        @group.schema("Child")
        class Child(Unregistered):
            pass

        assert Child.value.owner is Child

    with pytest.raises(native_AuthoringError, match="one Schema parent"):

        @group.schema("Multiple")
        class Multiple(Base, Unregistered):
            pass

        assert Multiple.id.owner is Multiple


@pytest.mark.parametrize(
    "abstract,message",
    [
        (True, "ir.storage.inherited_primary_key_redefinition"),
        (False, "ir.storage.concrete_parent_terminal"),
    ],
)
def test_engine_retains_storage_inheritance_diagnostics(abstract: bool, message: str) -> None:
    from dryv.compiler.modules.lowering import AuthoringValidationError, compile_ir

    group = dryv.group("storagerules")
    text = group.property("Text", dryv.property.string())

    @group.schema("Base", abstract=abstract, role=dryv.SchemaRole.ENTITY if not abstract else None)
    class Base(dryv.Schema):
        id = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.storage(None if abstract else "base").primary_key(cls.id)
            )

    @group.schema("Child", role=dryv.SchemaRole.ENTITY)
    class Child(Base):
        title = dryv.field(text)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            storage = dryv.storage("child")
            return dryv.SchemaFacets(storage=storage.primary_key(cls.id) if abstract else storage)

    assert Child.id.owner is Child
    with pytest.raises(AuthoringValidationError, match=message):
        compile_ir(dryv.app("storagerules").groups(group).snapshot())


def test_absent_operation_ports_emit_no_placeholder_schemas() -> None:
    from dryv.compiler.modules.lowering import compile_ir

    group = dryv.group("absent")
    text = group.property("Text", dryv.property.string())

    @group.schema("Payload")
    class Payload(dryv.Schema):
        value = dryv.field(text)

    group.operation("Neither", dryv.operation())
    group.operation("InputOnly", dryv.operation(input=Payload))
    group.operation("OutputOnly", dryv.operation(output=Payload))
    ir = compile_ir(dryv.app("absent").groups(group).snapshot())
    assert set(ir.schemas) == {"absent.Payload"}
    assert ir.operations["absent.Neither"].input is None
    assert ir.operations["absent.Neither"].output is None
    assert ir.operations["absent.InputOnly"].output is None
    assert ir.operations["absent.OutputOnly"].input is None


def test_transaction_calls_support_absent_operation_ports() -> None:
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    group = dryv.group("absentcalls")
    text = group.property("Text", dryv.property.string())

    @group.schema("Payload")
    class Payload(dryv.Schema):
        value = dryv.field(text)

    neither = group.operation(
        "Neither",
        dryv.operation().effects(reads=(Main.main,), transaction=dryv.Participation.PARTICIPANT),
    )
    output_only = group.operation(
        "OutputOnly",
        dryv.operation(output=Payload).effects(
            reads=(Main.main,), transaction=dryv.Participation.PARTICIPANT
        ),
    )
    input_only = group.operation(
        "InputOnly",
        dryv.operation(input=Payload).effects(
            reads=(Main.main,), transaction=dryv.Participation.PARTICIPANT
        ),
    )

    def steps(tx: dryv.Transaction[Payload]) -> dryv.Result[Payload]:
        assert tx.call("neither", neither) is None
        value = tx.call("produce", output_only)
        assert (
            tx.call("consume", input_only, dryv.bind(Payload.value, value.field(Payload.value)))
            is None
        )
        return dryv.result(Payload, dryv.bind(Payload.value, tx.input.field(Payload.value)))

    group.transaction("Program", store=Main.main, input=Payload, output=Payload, steps=steps)
    app = dryv.app("absentcalls").groups(group).stores(Main)
    app.provides(neither, input_only, output_only).access_store(Main.main, write=True)
    assert validate_runtime_ir(compile_ir(app.snapshot())).valid


def test_http_facets_preserve_contract_and_require_one_owner() -> None:
    import pytest
    from dryv.compiler.modules.lowering import compile_ir

    group = dryv.group("httpownership")
    text = group.property("Text", dryv.property.string())

    @group.schema("Payload")
    class Payload(dryv.Schema):
        value = dryv.field(text)

    operation = dryv.operation(input=Payload, output=Payload)
    other = dryv.operation(input=Payload, output=Payload)
    before = operation.raw.to_state()
    http = (
        dryv.http.post("/payload")
        .input(operation.input, dryv.body())
        .output(operation.output, dryv.respond(201))
    )
    operation.facets(dryv.OperationFacets(http=http))
    after = operation.raw.to_state()
    assert before.inputs == after.inputs and before.outputs == after.outputs
    assert before.access == after.access
    assert operation.ref is None
    with pytest.raises(native_AuthoringError, match="different operation"):
        other.facets(dryv.OperationFacets(http=http))
    with pytest.raises(native_AuthoringError, match="cannot be mutated"):
        http.failure(group.failure("Missing", "missing"), status=404)
    group.feature("Endpoint").operation("Create", operation)
    ir = compile_ir(dryv.app("httpownership").groups(group).provides(operation).snapshot())
    assert ir.operations["httpownership.Create"].facets.http is not None


def test_explicit_http_field_sources_use_existing_canonical_paths() -> None:
    from dryv.compiler.modules.lowering import compile_ir

    group = dryv.group("httpfields")
    text = group.property("Text", dryv.property.string())

    @group.schema("Input")
    class Input(dryv.Schema):
        id = dryv.field(text)
        search = dryv.field(text)
        agent = dryv.field(text)

    @group.schema("Output")
    class Output(dryv.Schema):
        result = dryv.field(text)

    operation = dryv.operation(input=Input, output=Output)
    operation.facets(
        dryv.OperationFacets(
            http=dryv.http.get("/items/{id}")
            .input(operation.input.field(Input.id), dryv.path("id"))
            .input(operation.input.field(Input.search), dryv.query("q"))
            .input(operation.input.field(Input.agent), dryv.header("X-Agent"))
            .output(operation.output, dryv.respond(200))
        )
    )
    group.feature("Endpoint").operation("Search", operation)
    ir = compile_ir(dryv.app("httpfields").groups(group).provides(operation).snapshot())
    http = ir.operations["httpfields.Search"].facets.http
    assert http is not None
    assert [(item.port.field, item.source.kind) for item in http.inputs] == [
        ("id", "path"),
        ("search", "query"),
        ("agent", "header"),
    ]


def test_main_example_preserves_field_paths_through_the_subprocess() -> None:
    import sys
    from pathlib import Path

    from dryv.compiler.modules.execution.project import capture_author_entrypoint
    from dryv.compiler.modules.lowering import compile_ir

    entrypoint = Path(__file__).resolve().parents[1] / "author.py"
    state = capture_author_entrypoint(str(entrypoint), python_executable=sys.executable).state
    ir = compile_ir(state)
    http = ir.operations["collaboration.LookupTask"].facets.http
    assert http is not None
    assert [(item.port.field, item.source.kind) for item in http.inputs] == [
        ("task_id", "path"),
        ("workspace_id", "query"),
        ("trace", "header"),
    ]
    assert ir.schemas["collaboration.Task"].extends is not None
    assert "id" not in ir.schemas["collaboration.Task"].fields
    assert ir.operations["collaboration.Signal"].input is None
    assert ir.operations["collaboration.Signal"].output is None


def test_projection_configuration_cannot_be_silently_discarded() -> None:
    from collaboration.models import Task

    assert dryv.project_field(Task.title).nullable().usage.nullable is True
    group = dryv.group("projectionaliases")
    with pytest.raises(native_AuthoringError, match="same source field twice"):

        @group.projection("Duplicate", source=Task, purpose=dryv.ProjectionPurpose.READ)
        class Duplicate(dryv.Schema):
            first = dryv.project_field(Task.title)
            second = dryv.project_field(Task.title)

        assert Duplicate.first.owner is Duplicate


def test_every_facade_export_has_an_ownership_and_semantics_review_entry() -> None:
    import re
    from pathlib import Path

    repository = next(
        parent for parent in Path(__file__).resolve().parents if (parent / "source/engine").is_dir()
    )
    decision = repository / "docs/reference/decisions/0021-python-authoring-design.md"
    matrix = decision.read_text().split("## Public API review matrix\n", 1)[1].split("\n## ", 1)[0]
    reviewed = set(re.findall(r"`([A-Za-z_]\w*)`", matrix))
    assert set(dryv.__all__) <= reviewed


def test_snapshot_literals_are_detached_without_changing_registration_identity() -> None:
    from dryv.author.contracts import SchemaState

    group = dryv.group("detached")
    text = group.property("Text", dryv.property.string())

    @group.schema("Payload")
    class Payload(dryv.Schema):
        values = dryv.field(text).array().default(["original"])

    app = dryv.app("detached").groups(group)
    first = app.snapshot()
    registered = next(item for item in first.declarations if item.kind == "schema")
    assert registered.identity is declaration(Payload).identity
    assert isinstance(registered.state, SchemaState)
    values = registered.state.fields["values"].default
    assert isinstance(values, list)
    values[0] = "changed snapshot"
    second = next(item.state for item in app.snapshot().declarations if item.kind == "schema")
    assert isinstance(second, SchemaState)
    assert second.fields["values"].default == ["original"]
