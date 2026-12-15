"""Retry is checked on the effective operation after merging authored defaults."""

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir
from dryv.compiler.modules.resolution.index import AuthoringValidationError
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_timeout_and_retry_scope_parity(tmp_path: Path) -> None:
    orders = dryv.Group("orders").timeout(20)
    reports = orders.feature("Reports").timeout(10).retry(max_attempts=2, backoff=1)
    reports.operation("Recent", dryv.Operation().role(dryv.OperationRole.LIST))
    reports.operation(
        "Search",
        dryv.Operation().role(dryv.OperationRole.SEARCH).timeout(5).retry(max_attempts=1),
    )
    orders.operation("Browse", dryv.Operation().role(dryv.OperationRole.LIST))
    audit = dryv.Group("audit")
    audit.operation("List", dryv.Operation().role(dryv.OperationRole.LIST))
    identifier = audit.property("Identifier", dryv.Property.string.uuid())
    audit.operation(
        "Export",
        dryv.Operation(output=identifier).authenticated().background().retry(max_attempts=1),
    )
    app = dryv.App("timings").timeout(30).retry(max_attempts=3).groups(orders, audit)
    ir = compile_ir(app.snapshot())
    export = ir.operations["audit.Export"]
    assert export.output and export.output.value.ref == "#/properties/primitives/audit.Identifier"
    assert export.execution.job and export.execution.job.inspect == "submitter"
    assert export.execution.job.cancel == "submitter" and export.execution.mode == "async"
    for name, seconds, attempts in [
        ("orders.Search", 5, 1),
        ("orders.Recent", 10, 2),
        ("orders.Browse", 20, 3),
        ("audit.List", 30, 3),
    ]:
        execution = ir.operations[name].execution
        assert execution.timeout and execution.timeout.seconds == seconds
        assert execution.retry and execution.retry.max_attempts == attempts
    assert semantic_ir_digest(ir) == semantic_ir_digest(typescript_example(tmp_path, "timings"))


def test_inherited_retries_cannot_make_a_create_repeatable() -> None:
    group = dryv.Group("orders").retry(max_attempts=3)
    create = group.operation("Create", dryv.Operation().role(dryv.OperationRole.CREATE))
    app = dryv.App("timings").groups(group)
    with pytest.raises(AuthoringValidationError, match=r"ir\.execution\.retry_unsafe"):
        compile_ir(app.snapshot())
    create.retry(max_attempts=1)
    compile_ir(app.snapshot())


def test_shared_group_does_not_choose_an_apps_timeout_by_accident() -> None:
    group = dryv.Group("orders")
    group.operation("List", dryv.Operation().role(dryv.OperationRole.LIST))
    first = dryv.App("first").groups(group).timeout(5)
    second = dryv.App("second").groups(group).timeout(10)
    project = dryv.Project("timings").apps(first, second)
    with pytest.raises(dryv.AuthoringError, match="conflicting application timeout"):
        project.snapshot()
    group.timeout(15)
    compile_ir(project.snapshot())


def test_audit_and_cache_agree_across_authors(tmp_path: Path) -> None:
    group = dryv.Group("catalog")
    title = group.property("Title", dryv.Property.string())
    personal = group.operation(
        "Personal",
        dryv.Operation(output=title).role(dryv.OperationRole.LIST).authenticated().cache(ttl=30),
    )
    public = group.operation(
        "Public",
        dryv.Operation(output=title).role(dryv.OperationRole.LIST).cache(ttl=10, shared=True),
    )
    group.operation(
        "Publish",
        dryv.Operation().role(dryv.OperationRole.CREATE).audit().invalidates(personal, public),
    )
    ir = compile_ir(dryv.App("catalog").groups(group).snapshot())
    private_cache = ir.operations["catalog.Personal"].execution.cache
    assert private_cache and not private_cache.shared
    public_cache = ir.operations["catalog.Public"].execution.cache
    assert public_cache and public_cache.shared
    write = ir.operations["catalog.Publish"].execution
    assert write.audit and write.audit.required
    assert [ref.ref for ref in write.invalidates] == [
        "#/operations/catalog.Personal",
        "#/operations/catalog.Public",
    ]
    assert semantic_ir_digest(ir) == semantic_ir_digest(typescript_example(tmp_path, "cacheaudit"))
