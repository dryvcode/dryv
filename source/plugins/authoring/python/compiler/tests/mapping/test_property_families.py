"""Independent declarations match family lowering through the real interpreter path."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from dryv.compiler.contracts.diagnostics import ProjectPythonError
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir

FAMILIES = """from dryv.author import dryv
shared = dryv.Group("shared")
@shared.property("Name")
class Name(dryv.Property[str]):
    base = dryv.Property.string().normalize(dryv.Normalize.trim()).length(min=1, max=100)
    allowEmpty = base.derive().length(min=0)
@shared.schema("Profile")
class Profile(dryv.Schema):
    name = dryv.Field(Name)
    nickname = dryv.Field(Name.allowEmpty).optional().nullable()
app = dryv.App("families").groups(shared)
"""
EXPLICIT = """from dryv.author import dryv
shared = dryv.Group("shared")
Name = shared.property("Name", dryv.Property.string().normalize(dryv.Normalize.trim()).length(min=1, max=100))
AllowEmpty = shared.property("Name.allowEmpty", dryv.Property.string().normalize(dryv.Normalize.trim()).length(min=0, max=100))
@shared.schema("Profile")
class Profile(dryv.Schema):
    name = dryv.Field(Name)
    nickname = dryv.Field(AllowEmpty).optional().nullable()
app = dryv.App("families").groups(shared)
"""


def test_subprocess_family_contracts_match_independent_explicit_properties(tmp_path: Path) -> None:
    family, explicit = tmp_path / "family.py", tmp_path / "explicit.py"
    family.write_text(FAMILIES)
    explicit.write_text(EXPLICIT)
    first = compile_ir(
        capture_author_entrypoint(str(family), python_executable=sys.executable).state
    )
    repeat = compile_ir(
        capture_author_entrypoint(str(family), python_executable=sys.executable).state
    )
    second = compile_ir(
        capture_author_entrypoint(str(explicit), python_executable=sys.executable).state
    )
    assert first == repeat == second
    assert semantic_ir_digest(first) == semantic_ir_digest(second)
    primitive = first.properties.primitives["shared.Name.allowEmpty"]
    assert primitive.type == "string"
    assert primitive.normalization is not None and primitive.normalization.trim is True
    assert primitive.group.ref == "#/groups/shared"


def test_uncomposed_family_reference_is_rejected() -> None:
    shared, domain = dryv.Group("shared"), dryv.Group("domain")

    @shared.property("Name")
    class Name(dryv.Property[str]):
        base = dryv.Property.string()

    @domain.schema("Profile")
    class Profile(dryv.Schema):
        name = dryv.Field(Name)

    with pytest.raises(ValueError, match=r"unregistered|reachable|composed"):
        compile_ir(dryv.App("isolated").groups(domain).snapshot())


def test_canonical_collisions_across_group_and_family_paths_do_not_overwrite() -> None:
    outer, nested = dryv.Group("shared"), dryv.Group("shared.Name")
    outer.property("Name.allowEmpty", dryv.Property.string())
    nested.property("allowEmpty", dryv.Property.string())
    with pytest.raises(ValueError, match="duplicate canonical"):
        compile_ir(dryv.App("collision").groups(outer, nested).snapshot())


def test_failed_project_capture_can_be_fixed_without_retaining_family_state(tmp_path: Path) -> None:
    source = tmp_path / "author.py"
    source.write_text(
        FAMILIES.replace(
            "    allowEmpty = base.derive().length(min=0)",
            "    allowEmpty = dryv.Property.string()",
        )
    )
    with pytest.raises(ProjectPythonError, match="derive"):
        capture_author_entrypoint(str(source), python_executable=sys.executable)
    source.write_text(FAMILIES)
    captured = capture_author_entrypoint(str(source), python_executable=sys.executable)
    assert (
        compile_ir(captured.state).schemas["shared.Profile"].fields["name"].ref
        == "#/properties/primitives/shared.Name"
    )
    for declaration in captured.state.declarations:
        assert declaration.origin is not None
        assert declaration.origin.path == str(source)
        assert declaration.origin.line is not None
        assert declaration.origin.line > 0


def test_complete_review_example_compiles_and_validates_through_project_python() -> None:
    example = Path(__file__).resolve().parents[7] / (
        "source/plugins/authoring/python/compiler/tests/consumers/capability_examples/propertyfamilies.py"
    )
    ir = compile_ir(capture_author_entrypoint(str(example), python_executable=sys.executable).state)
    assert set(ir.properties.primitives) == {
        "shared.Name",
        "shared.Name.allowEmpty",
        "shared.Name.untrimmed",
        "shared.Count",
        "shared.Count.positive",
        "shared.LongText",
    }
    assert (
        ir.schemas["profiles.Profile"].fields["quantity"].ref
        == "#/properties/primitives/shared.Count.positive"
    )
    assert ir.schemas["profiles.Profile"].fields["previousName"].nullable is True
    untrimmed = ir.properties.primitives["shared.Name.untrimmed"]
    assert untrimmed.type == "string" and untrimmed.normalization is None


def test_explicit_null_and_fractional_offsets_reach_semantic_ir() -> None:
    group = dryv.Group("timing")
    group.property("Empty", dryv.Property.literal(None))
    group.property(
        "Later",
        dryv.Property.temporal.instant()
        .precision("millisecond")
        .future(dryv.Property.temporal.offset(seconds=1.125, milliseconds=6)),
    )
    snapshot = dryv.App("calendar").groups(group).snapshot()
    ir = compile_ir(snapshot)
    assert ir.properties.literals["timing.Empty"].value is None
    delta = ir.properties.temporal["timing.Later"].future
    assert delta is not None and delta is not True
    assert (delta.seconds, delta.milliseconds) == (1, 131)


def test_submillisecond_offset_cannot_be_truncated() -> None:
    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    group = dryv.Group("timing")
    group.property(
        "Later",
        dryv.Property.temporal.instant()
        .precision("microsecond")
        .future(dryv.Property.temporal.offset(seconds=0.0001)),
    )
    with pytest.raises(AuthoringValidationError, match="whole milliseconds"):
        compile_ir(dryv.App("calendar").groups(group).snapshot())
