"""Decorated enums compile to the existing enum contracts through project Python."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir

DECORATED = """from enum import StrEnum
from dryv.author import dryv
group = dryv.Group("reviews")
feature = group.feature("Moderation")
@feature.property("Status", dryv.Property.enum)
class Status(StrEnum):
    pending = "pending"
    approved = "approved"
@group.schema("Review")
class Review(dryv.Schema):
    status = dryv.Field(Status).default(Status.pending)
app = dryv.App("reviews").groups(group)
"""
EXPLICIT = """from enum import StrEnum
from dryv.author import dryv
group = dryv.Group("reviews")
feature = group.feature("Moderation")
class StatusValue(StrEnum):
    pending = "pending"
    approved = "approved"
Status = feature.property("Status", dryv.Property.enum(StatusValue))
@group.schema("Review")
class Review(dryv.Schema):
    status = dryv.Field(Status).default(StatusValue.pending)
app = dryv.App("reviews").groups(group)
"""


def test_decorator_matches_independent_explicit_enum_through_subprocess(tmp_path: Path) -> None:
    decorated, explicit = tmp_path / "author.py", tmp_path / "explicit.py"
    decorated.write_text(DECORATED)
    explicit.write_text(EXPLICIT)
    captured = capture_author_entrypoint(str(decorated), python_executable=sys.executable)
    first = compile_ir(captured.state)
    repeated = compile_ir(
        capture_author_entrypoint(str(decorated), python_executable=sys.executable).state
    )
    equivalent = compile_ir(
        capture_author_entrypoint(str(explicit), python_executable=sys.executable).state
    )
    assert first == repeated == equivalent
    assert semantic_ir_digest(first) == semantic_ir_digest(equivalent)
    result = validate_runtime_ir(first)
    assert result.valid, result.diagnostics
    assert first.properties.enums["reviews.Status"].feature is not None
    assert first.properties.enums["reviews.Status"].feature.ref == "#/features/reviews.Moderation"
    assert all(
        item.origin is not None and item.origin.path == str(decorated)
        for item in captured.state.declarations
    )


def test_unreachable_enum_failure_does_not_affect_later_app_capture() -> None:
    from enum import StrEnum

    shared, domain = dryv.Group("shared"), dryv.Group("domain")

    @shared.property("Status", dryv.Property.enum)
    class Status(StrEnum):
        ready = "ready"

    @domain.schema("Result")
    class Result(dryv.Schema):
        status = dryv.Field(Status)

    with pytest.raises(ValueError, match=r"unregistered|reachable|composed"):
        compile_ir(dryv.App("isolated").groups(domain).snapshot())
    app = dryv.App("composed").groups(shared, domain)
    assert compile_ir(app.snapshot()) == compile_ir(app.snapshot())
