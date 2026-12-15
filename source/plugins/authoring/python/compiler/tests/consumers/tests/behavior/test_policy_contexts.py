"""Policy rules consume their required context, and context references lower afresh."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from tests.support.compilation import typescript_example


def test_policy_rules_cannot_rebind_a_same_named_foreign_context() -> None:
    domain = dryv.Group("policy_context")
    Id = domain.property("Id", dryv.Property.string.uuid())

    class Required(dryv.Context):
        user = dryv.slot(Id)

    class Other(dryv.Context):
        user = dryv.slot(Id)

    rule = domain.expression(
        "Allowed",
        contexts=Other,
        build=lambda context: dryv.expression.equal(
            context.field(Other.user), context.field(Other.user)
        ),
    )
    with pytest.raises(
        dryv.AuthoringError, match="Policy rule belongs to a different required context"
    ):
        domain.policy("Manage", requires=Required, rule=rule)
    domain.policy("Manage", requires=Other, rule=rule)
    assert validate_runtime_ir(
        compile_ir(dryv.App("policy_context").groups(domain).snapshot())
    ).valid


def test_provided_policy_context_does_not_become_rule_input() -> None:
    domain = dryv.Group("policy_provided")
    Flag = domain.property("Flag", dryv.Property.boolean())

    class Provided(dryv.Context):
        allowed = dryv.slot(Flag)

    rule = domain.expression(
        "Allowed", contexts=Provided, build=lambda context: context.field(Provided.allowed)
    )
    with pytest.raises(dryv.AuthoringError, match="required context"):
        domain.policy("Manage", provides=Provided, rule=rule)


def test_policy_schema_references_are_deferred_until_capture_and_failed_capture_recovers() -> None:
    domain = dryv.Group("deferred_policy")
    Id = domain.property("Id", dryv.Property.string.uuid())

    class User(dryv.Schema):
        id = dryv.Field(Id)

    class Required(dryv.Context):
        user = dryv.slot(User)

    class Provided(dryv.Context):
        actor = dryv.slot(User)

    domain.policy("Manage", requires=Required, provides=Provided)
    app = dryv.App("deferred_policy").groups(domain)
    with pytest.raises(dryv.AuthoringError, match="registered"):
        app.snapshot()
    domain.schema("User")(User)
    assert validate_runtime_ir(compile_ir(app.snapshot())).valid


def test_policy_required_provided_contexts_and_rule_match_independent_typescript(
    tmp_path: Path,
) -> None:
    from capability_examples.policycontexts import app

    actual = compile_ir(app.snapshot())
    expected = typescript_example(tmp_path, "policycontexts")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))


def test_policy_context_contracts_compile_through_actual_project_interpreter() -> None:
    entry = Path(__file__).resolve().parents[2] / "policycontexts_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


@pytest.mark.parametrize("direction", ["requires", "provides"])
def test_policy_context_reference_reachability_and_app_isolation(direction: str) -> None:
    domain = dryv.Group("policy_owner")
    actors = dryv.Group("actors")
    Id = actors.property("Id", dryv.Property.string.uuid())

    @actors.schema("Actor")
    class Actor(dryv.Schema):
        id = dryv.Field(Id)

    class ActorContext(dryv.Context):
        actor = dryv.slot(Actor)

    if direction == "requires":
        domain.policy("Manage", requires=ActorContext, custom=True)
    else:
        domain.policy("Manage", provides=ActorContext)
    incomplete = dryv.App("incomplete").groups(domain)
    with pytest.raises(dryv.AuthoringError, match="not reachable"):
        incomplete.snapshot()
    complete = dryv.App("complete").groups(domain, actors)
    assert validate_runtime_ir(compile_ir(complete.snapshot())).valid
    with pytest.raises(dryv.AuthoringError, match="not reachable"):
        incomplete.snapshot()


def test_context_free_rules_preserve_explicit_required_context_without_inferring_provided_values() -> (
    None
):
    domain = dryv.Group("policy_defaults")
    Id = domain.property("Id", dryv.Property.string.uuid())

    class Required(dryv.Context):
        actor = dryv.slot(Id)

    Allowed = domain.expression("Allowed", dryv.expression.value(True))
    domain.policy("Manage", requires=Required, rule=Allowed)
    ir = compile_ir(dryv.App("policy_defaults").groups(domain).snapshot())
    context = ir.policies["policy_defaults.Manage"].context
    assert context is not None
    assert context.requires is not None and set(context.requires) == {"actor"}
    assert context.provides is None


def test_policy_rule_reachability_and_duplicate_registration_preserve_owned_identity() -> None:
    rules = dryv.Group("policy_rules")
    domain = dryv.Group("policy_owners")
    Allowed = rules.expression("Allowed", dryv.expression.value(True))
    domain.policy("Manage", rule=Allowed)
    with pytest.raises(dryv.AuthoringError, match="duplicate"):
        domain.policy("Manage")
    app = dryv.App("policy_owners").groups(domain)
    with pytest.raises(dryv.AuthoringError, match="not reachable"):
        app.snapshot()
    app.groups(rules)
    ir = compile_ir(app.snapshot())
    assert set(ir.policies) == {"policy_owners.Manage"}
    assert ir.policies["policy_owners.Manage"].context is None
    assert semantic_ir_digest(ir) == semantic_ir_digest(compile_ir(app.snapshot()))
