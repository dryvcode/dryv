"""Behavior metadata is authorable without exposing native declaration objects."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from capability_examples.behavior_metadata import app
from tests.support.compilation import typescript_example


def test_policy_failure_and_event_metadata_matches_independent_typescript(tmp_path: Path) -> None:
    actual = compile_ir(app.snapshot())
    event = actual.events["behavior_metadata.Changed"]
    assert event.delivery == "at-least-once"
    assert event.live is not None and event.live.path == "/changes"
    assert event.live.across and event.live.access().required() == {
        "#/policies/behavior_metadata.Manage"
    }
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "behavior_metadata")
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_behavior_metadata_compiles_through_the_actual_project_interpreter() -> None:
    entry = Path(__file__).resolve().parents[2] / "behavior_metadata_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


def test_behavior_metadata_does_not_infer_access_or_implementation_and_snapshots_remain_detached() -> (
    None
):
    domain = dryv.Group("metadata_ownership")
    policy = domain.policy("Manage", custom=True).role(dryv.PolicyRole.AUTHORIZATION)
    denied = domain.failure("Denied", "DENIED").tags("before")
    domain.operation("Change", dryv.Operation().requires(policy).failures(denied))
    application = dryv.App("metadata_ownership").groups(domain)
    before = compile_ir(application.snapshot())
    denied.tags("after")
    after = compile_ir(application.snapshot())
    assert before.failures["metadata_ownership.Denied"].tags == ["before"]
    assert after.failures["metadata_ownership.Denied"].tags == ["after"]
    assert not after.applications["metadata_ownership"].provides
    assert not after.applications["metadata_ownership"].stores
    with pytest.raises(dryv.AuthoringError, match="empty"):
        policy.description("")
    assert semantic_ir_digest(compile_ir(application.snapshot())) == semantic_ir_digest(after)
