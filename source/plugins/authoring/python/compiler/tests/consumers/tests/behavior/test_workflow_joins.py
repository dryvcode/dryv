"""Independent canonical evidence for all-join and race output contracts."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from capability_examples.joins import app
from tests.support.compilation import typescript_example


def test_workflow_join_outputs_compile_through_subprocess_and_engine() -> None:
    entry = Path(__file__).resolve().parents[2] / "joins_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


def test_all_join_and_first_success_outputs_match_independent_typescript(tmp_path: Path) -> None:
    expected = typescript_example(tmp_path, "joins")
    actual = compile_ir(app.snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_execution_workflow_selection_order_does_not_change_canonical_meaning() -> None:
    from capability_examples.joins import Race, Together

    before = semantic_ir_digest(compile_ir(app.snapshot()))
    try:
        app.execution(None, Race, Together)
        assert semantic_ir_digest(compile_ir(app.snapshot())) == before
    finally:
        app.execution(None, Together, Race)


def test_missing_race_branch_output_has_an_engine_diagnostic_and_capture_recovers() -> None:
    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    from capability_examples.joins import winner

    original = list(winner.bindings)
    baseline = semantic_ir_digest(compile_ir(app.snapshot()))
    try:
        winner.bindings.pop()
        with pytest.raises(
            AuthoringValidationError,
            match=r"ir\.execution\.workflow_invalid.*first-success joins require one output binding per branch and output",
        ):
            compile_ir(app.snapshot())
    finally:
        winner.bindings[:] = original
    assert semantic_ir_digest(compile_ir(app.snapshot())) == baseline


def test_join_sources_must_belong_to_their_declared_branch() -> None:
    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    from capability_examples.joins import Echo, both, left, right

    original = list(both.bindings)
    try:
        both.bindings[0] = (left, 0, right.output(Echo.output))
        with pytest.raises(
            AuthoringValidationError,
            match=r"ir\.execution\.workflow_invalid.*join binding source must belong to its declared branch",
        ):
            compile_ir(app.snapshot())
    finally:
        both.bindings[:] = original
    assert validate_runtime_ir(compile_ir(app.snapshot())).valid


def test_join_rejects_foreign_workflow_values_duplicate_outputs_and_reused_pairing() -> None:
    from capability_examples.joins import Echo, Input, Message, Winner

    flow = dryv.Workflow(inputs=Input, outputs=Winner)
    join = dryv.Join(mode="first-success", outputs=Winner)
    fork = dryv.Fork(join)
    branch = dryv.Call(Echo).input(Echo.input, flow.input(Input.message))
    join.bind(branch, Winner.message, branch.output(Echo.output))
    with pytest.raises(dryv.AuthoringError, match="Duplicate join"):
        join.bind(branch, Winner.message, branch.output(Echo.output))
    with pytest.raises(dryv.AuthoringError, match="paired fork"):
        dryv.Fork(join)
    foreign = dryv.Workflow(inputs=Input)
    other = dryv.Call(Echo).input(Echo.input, foreign.input(Input.message))
    flow.step("fork", fork).step("branch", branch).step("other", other).step("join", join)
    flow.start(fork).transition(fork, branch).transition(fork, other)
    flow.transition(branch, join).transition(other, join)
    join.bind(other, Winner.message, other.output(Echo.output))
    flow.output(Winner.message, join.output(Winner.message))
    # Local output ownership alone cannot legitimize a foreign input dependency.
    with pytest.raises(dryv.AuthoringError, match="another workflow"):
        flow.raw.to_state()
    assert Message is Echo.input.schema


def test_workflow_symbols_cannot_choose_python_branches() -> None:
    from capability_examples.joins import Input, Together

    with pytest.raises(TypeError, match="Symbolic workflow values"):
        bool(Together.input(Input.message))
