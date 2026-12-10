"""Control flow has independent Engine/TypeScript evidence, not only adapter assertions."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.persistence.transaction import Transaction
from dryv.author.modules.persistence.transaction_values import Scope
from dryv.author.modules.persistence.transactions import TransactionBuilder
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from capability_examples.controlflow import Check, Denied, Increment, Positive, Request, app
from tests.support.compilation import typescript_example


def test_transaction_controlflow_compiles_through_subprocess_and_engine() -> None:
    entrypoint = Path(__file__).resolve().parents[2] / "controlflow_author.py"
    captured = capture_author_entrypoint(str(entrypoint), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


def test_transaction_controlflow_matches_independent_typescript(tmp_path: Path) -> None:
    expected = typescript_example(tmp_path, "controlflow")
    actual = compile_ir(app.snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_child_failure_expires_values_and_does_not_poison_next_capture() -> None:
    root = Transaction(TransactionBuilder(), Request, Scope())
    captured: list[dryv.Value[int]] = []

    def fail(child: dryv.Transaction[Request]) -> None:
        captured.append(child.literal(1))
        raise ValueError("invalid configuration")

    with pytest.raises(ValueError, match="invalid configuration"):
        root.savepoint("failed", fail)
    assert not captured[0].scope.active
    with pytest.raises(dryv.AuthoringError, match="escaped"):
        root.require(Positive, Denied, dryv.bind(Check.amount, captured[0]))
    root.require(Positive, Denied, dryv.bind(Check.amount, root.literal(1)))
    assert validate_runtime_ir(compile_ir(app.snapshot())).valid


def test_context_binding_variants_reject_foreign_duplicate_and_incomplete_contexts() -> None:
    class Other(dryv.Context):
        amount = dryv.slot(Increment.output)

    root = Transaction(TransactionBuilder(), Request, Scope())
    value = root.literal(1)
    with pytest.raises(dryv.AuthoringError, match="different context"):
        root.branch("foreign", Positive, dryv.bind(Other.amount, value), yes=lambda child: None)
    binding = dryv.bind(Check.amount, value)
    with pytest.raises(dryv.AuthoringError, match="Duplicate context binding"):
        root.evaluate("duplicate", Increment, binding, binding)
    with pytest.raises(dryv.AuthoringError, match="Missing context bindings"):
        root.require(Positive, Denied)
