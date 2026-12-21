"""Group-owned application declarations share the typed App contract and fresh graph capture."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.access import StoreAccess
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from tests.support.compilation import typescript_example


def test_group_application_returns_a_typed_handle_and_retains_its_canonical_owner() -> None:
    domain = dryv.Group("experience")
    web = domain.surface("Web", dryv.Surface("web"))
    child = domain.application("CatalogApplication").surfaces(web)
    assert isinstance(child, dryv.App)
    root = dryv.App("catalog").groups(domain)
    ir = compile_ir(root.snapshot())
    assert set(ir.applications) == {"catalog", "experience.CatalogApplication"}
    assert ir.applications["experience.CatalogApplication"].group is not None
    assert ir.applications["experience.CatalogApplication"].group.ref == "#/groups/experience"
    assert validate_runtime_ir(ir).valid


def test_group_application_collects_its_explicit_groups_stores_and_access_without_inference() -> (
    None
):
    experience = dryv.Group("experience")
    data = dryv.Group("data")
    Id = data.property("Id", dryv.Property.string.uuid())

    @data.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        id = dryv.Field(Id)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items"))

    class Database(dryv.Stores):
        main = dryv.Store("main")

    child = experience.application("Database").groups(data).stores(Database)
    root = dryv.App("root").groups(experience)
    before = compile_ir(root.snapshot())
    assert set(before.schemas) == {"data.Item"}
    assert set(before.stores) == {"main"}
    assert not before.applications["experience.Database"].stores
    child.access(StoreAccess(read=True, write=True))
    after = compile_ir(root.snapshot())
    assert after.applications["experience.Database"].stores[0].write
    assert not after.applications["root"].stores
    assert semantic_ir_digest(after) == semantic_ir_digest(compile_ir(root.snapshot()))


def test_group_application_cannot_be_registered_twice_or_as_a_root() -> None:
    domain = dryv.Group("experience")
    child = domain.application("Child")
    with pytest.raises(dryv.AuthoringError, match="duplicate"):
        domain.application("Child")
    with pytest.raises(dryv.AuthoringError, match="Group-owned"):
        child.snapshot()
    with pytest.raises(dryv.AuthoringError, match="Group-owned"):
        dryv.Project("invalid").apps(child).snapshot()
    assert validate_runtime_ir(compile_ir(dryv.App("root").groups(domain).snapshot())).valid


def test_group_application_conflicting_store_identity_fails_without_poisoning_other_apps() -> None:
    domain = dryv.Group("experience")

    class One(dryv.Stores):
        main = dryv.Store("main")

    class Two(dryv.Stores):
        main = dryv.Store("main")

    child = domain.application("Child").stores(One)
    invalid = dryv.App("invalid").groups(domain).stores(Two)
    with pytest.raises(dryv.AuthoringError, match="store"):
        invalid.snapshot()
    valid = dryv.App("valid").groups(domain)
    assert validate_runtime_ir(compile_ir(valid.snapshot())).valid
    child.access(StoreAccess(read=True))
    assert compile_ir(valid.snapshot()).applications["experience.Child"].stores[0].read


def test_recursive_application_group_composition_terminates_without_duplicating_declarations() -> (
    None
):
    domain = dryv.Group("recursive")
    domain.application("Child").groups(domain)
    root = dryv.App("root").groups(domain)
    ir = compile_ir(root.snapshot())
    assert set(ir.groups) == {"recursive"}
    assert set(ir.applications) == {"root", "recursive.Child"}


def test_group_applications_match_independently_authored_typescript(tmp_path: Path) -> None:
    from capability_examples.groupapps import app

    actual = compile_ir(app.snapshot())
    relays = actual.applications["experience.Gateway"].relays
    assert relays is not None and len(relays) == 1
    assert relays[0].application.ref == "#/applications/experience.Api"
    assert relays[0].operation.ref == "#/operations/data.Echo"
    assert relays[0].policies[0].ref == "#/policies/data.Permit"
    expected = typescript_example(tmp_path, "groupapps")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_group_applications_compile_through_actual_project_interpreter() -> None:
    entry = Path(__file__).resolve().parents[2] / "groupapps_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


def test_project_store_defaults_apply_to_reachable_group_apps_without_leaking_to_plain_capture() -> (
    None
):
    experience = dryv.Group("project_experience")
    child = experience.application("Child").access(StoreAccess(read=True))
    root = dryv.App("project_root").groups(experience)

    class Database(dryv.Stores):
        main = dryv.Store("main")

    project = dryv.Project("group_project").stores(Database).apps(root)
    before = compile_ir(project.snapshot())
    assert before.applications["project_experience.Child"].stores[0].read
    assert not before.applications["project_root"].stores
    with pytest.raises(dryv.AuthoringError, match="unambiguous default"):
        root.snapshot()
    assert semantic_ir_digest(compile_ir(project.snapshot())) == semantic_ir_digest(before)
    assert isinstance(child, dryv.App)


def test_reachable_group_app_groups_reject_conflicting_names_then_capture_recovers() -> None:
    experience = dryv.Group("app_groups")
    first = dryv.Group("same")
    second = dryv.Group("same")
    experience.application("Child").groups(first)
    root = dryv.App("root").groups(experience, second)
    with pytest.raises(dryv.AuthoringError, match="conflicting group"):
        root.snapshot()
    valid = dryv.App("valid").groups(experience)
    assert set(compile_ir(valid.snapshot()).groups) == {"app_groups", "same"}


def test_entrypoint_loaders_select_the_root_when_group_apps_are_exported(tmp_path: Path) -> None:
    from dryv.compiler.modules.execution.entrypoint import load_author_entrypoint

    source = tmp_path / "author.py"
    source.write_text(
        "from dryv.author import dryv\n"
        "domain = dryv.Group('experience')\n"
        "child_app = domain.application('Child')\n"
        "app = dryv.App('root').groups(domain)\n"
    )
    loaded = load_author_entrypoint(str(source))
    assert loaded.exported_names == ("app",)
    assert set(compile_ir(loaded.author.snapshot()).applications) == {"root", "experience.Child"}
    captured = capture_author_entrypoint(str(source), python_executable=sys.executable)
    assert set(compile_ir(captured.state).applications) == {"root", "experience.Child"}


def test_group_application_cannot_silently_discard_document_info() -> None:
    domain = dryv.Group("document_owner")
    child = domain.application("Child")
    with pytest.raises(dryv.AuthoringError, match="Document info belongs to capture roots"):
        child.info(title="Not application metadata")
    root = dryv.App("root").info(title="Root document").groups(domain)
    assert compile_ir(root.snapshot()).info.title == "Root document"
