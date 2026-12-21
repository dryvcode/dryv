from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.access import AppAccess
from dryv.author.contracts.diagnostics import AuthoringError

from dryv.compiler.modules.execution.entrypoint import load_author_entrypoint
from dryv.compiler.modules.lowering.compile import compile_app


def test_project_compiles_shared_groups_once_and_keeps_explicit_names() -> None:
    domain = dryv.group("domain")
    identifier = domain.property("Id", dryv.Property.string.uuid())

    @domain.schema("Customer")
    class Customer(dryv.Schema):
        id = dryv.Field(identifier)

    api = dryv.app("api").groups(domain)
    api.group("api.orders")
    database = dryv.app("database").groups(domain)
    ir = compile_app(dryv.project("shop").apps(api, database))
    assert sorted(ir.applications) == ["api", "database"]
    assert sorted(ir.schemas) == ["domain.Customer"]
    assert "api.orders" in ir.groups
    assert ir == compile_app(dryv.project("shop").apps(database, api))


def test_conflicting_canonical_groups_and_apps_are_rejected() -> None:
    a = dryv.app("a").groups(dryv.group("shared"))
    b = dryv.app("b").groups(dryv.group("shared"))
    with pytest.raises(AuthoringError, match="conflicting group shared"):
        dryv.project("shop").apps(a, b).snapshot()
    with pytest.raises(AuthoringError, match="duplicate project application"):
        dryv.project("shop").apps(a, dryv.app("a"))
    with pytest.raises(AuthoringError, match="at least one application"):
        dryv.project("shop").snapshot()


def test_loader_uses_explicit_project_despite_module_level_child_apps(tmp_path: Path) -> None:
    source = tmp_path / "contracts.py"
    source.write_text(
        'from dryv.author import dryv\na = dryv.app("a")\nb = dryv.app("b")\nproject = dryv.project("shop").apps(a,b)\n'
    )
    loaded = load_author_entrypoint(str(source))
    assert sorted(compile_app(loaded.author).applications) == ["a", "b"]


def test_operation_participation_preserves_provider_application_and_contract() -> None:
    domain = dryv.group("domain")
    create = domain.operation("CreateOrder", dryv.Operation())
    database = dryv.app("database").groups(domain).provides(create)
    api = (
        dryv.app("api")
        .groups(domain)
        .provides(create)
        .access(AppAccess(database, operations=(create,)))
    )
    web = dryv.app("web").groups(domain).access(AppAccess(api, operations=(create,)))
    ir = compile_app(dryv.project("shop").apps(database, api, web))
    assert not ir.applications["web"].provides
    assert ir.applications["web"].consumes[0].application.ref == "#/applications/api"
