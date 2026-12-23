"""Canonical value-flow and structured parallel workflow validation."""

from __future__ import annotations

from collections.abc import Iterable

from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.behavior.execution import ExecutionValue
from dryv.engine.contracts.semantic.behavior.workflows import (
    ForkStep,
    JoinStep,
    WaitStep,
    Workflow,
    WorkflowStep,
)
from dryv.engine.contracts.semantic.definitions.schemas import FieldShape, SchemaField
from dryv.engine.modules.semantic.operations import guaranteed_policies, operation_input_fields
from dryv.engine.modules.semantic.schemas import effective_fields


def shape(ir: DryvIR, ref: str) -> FieldShape:
    return FieldShape(kind="schema" if ref.startswith("#/schemas/") else "property", ref=ref)


def children(ir: DryvIR, value: FieldShape) -> dict[str, FieldShape]:
    if value.ref is None or value.array is not None:
        raise ValueError("value binding path must traverse a named object")
    if value.ref.startswith("#/schemas/"):
        return dict(effective_fields(ir, value.ref.removeprefix("#/schemas/")))
    if value.ref.startswith("#/properties/composites/"):
        return dict(
            ir.properties.composites[value.ref.removeprefix("#/properties/composites/")].fields
        )
    raise ValueError("value binding path does not traverse a named object")


def resolve_path(ir: DryvIR, ref: str, path: list[str]) -> FieldShape:
    current = shape(ir, ref)
    for segment in path:
        if current.optional or current.nullable:
            raise ValueError("binding paths cannot dereference optional or nullable values")
        if current.array is not None:
            if (
                not segment.isdecimal()
                or current.array.min is None
                or int(segment) >= current.array.min
            ):
                raise ValueError(
                    "array binding index must be guaranteed by canonical minimum length"
                )
            current = current.model_copy(update={"array": None})
        else:
            fields = children(ir, current)
            if segment not in fields:
                raise ValueError(f"unknown binding field {segment}")
            child = fields[segment]
            if isinstance(current, SchemaField) and current.sensitive:
                # Selecting a child never declassifies its enclosing object.
                child = SchemaField.model_validate(child.model_dump(by_alias=True)).model_copy(
                    update={"sensitive": True}
                )
            current = child
    return current


def source_shape(ir: DryvIR, op: Operation, value: ExecutionValue) -> FieldShape:
    if value.kind == "output":
        if op.output is None:
            raise ValueError("event output binding requires an operation output")
        result = shape(ir, op.output.value.ref)
        if op.output.array is not None:
            result = result.model_copy(update={"array": op.output.array})
        if not value.path:
            return result
        if result.array is not None:
            raise ValueError("array output payload mapping requires a named adapter operation")
        return resolve_path(ir, op.output.value.ref, value.path)
    if value.kind == "input":
        if op.input is not None and op.input.schema_ is not None:
            return resolve_path(ir, op.input.schema_.ref, value.path)
        if not value.path:
            raise ValueError(
                "named-input emissions must identify a field or explicit object mapping"
            )
        field = next(
            (item for item in operation_input_fields(ir, op) if item.name == value.path[0]), None
        )
        if field is None or field.value is None:
            raise ValueError("event payload input field does not resolve")
        return resolve_path(ir, field.value.ref, value.path[1:])
    if value.kind == "policy":
        assert value.policy is not None and value.name is not None
        if value.policy.ref not in guaranteed_policies(ir, op):
            raise ValueError("event payload policy must be required by the operation")
        policy = ir.policies.get(value.policy.ref.removeprefix("#/policies/"))
        provided = (
            None
            if policy is None or policy.context is None
            else (policy.context.provides or {}).get(value.name)
        )
        if provided is None:
            raise ValueError("event payload policy value does not resolve")
        return resolve_path(ir, provided.ref, value.path)
    raise ValueError("literal/object values require an explicit target shape")


def validate_payload(ir: DryvIR, op: Operation, source: ExecutionValue, target: FieldShape) -> None:
    if source.kind == "literal":
        from dryv.engine.modules.semantic.validation.common.values import _matches_field_target

        assert source.value is not None
        field = SchemaField.model_validate(target.model_dump(by_alias=True))
        if not _matches_field_target(ir, field, source.value):
            raise ValueError("literal event payload does not match its canonical target")
        return
    if source.kind == "object":
        fields = children(ir, target)
        if not source.fields.keys() <= fields.keys() or any(
            not field.optional and name not in source.fields for name, field in fields.items()
        ):
            raise ValueError(
                "event payload mapping must supply required fields and cannot invent fields"
            )
        for name, value in source.fields.items():
            validate_payload(ir, op, value, fields[name])
        return
    actual = source_shape(ir, op, source)
    if (
        actual.ref != target.ref
        or actual.kind != target.kind
        or actual.geometry != target.geometry
        or (actual.array is None) != (target.array is None)
    ):
        raise ValueError("event payload source and target types differ")
    if actual.optional or (actual.nullable and not target.nullable):
        raise ValueError("event payload source may be absent or null for a required target")


def validate_calls(ir: DryvIR) -> None:
    complete: set[str] = set()
    active: set[str] = set()

    def visit(name: str) -> None:
        if name in active:
            raise ValueError("durable workflow calls cannot recurse")
        if name in complete:
            return
        active.add(name)
        for step in ir.workflows[name].steps.values():
            if isinstance(step, WorkflowStep):
                target = step.workflow.ref.removeprefix("#/workflows/")
                if target not in ir.workflows:
                    raise ValueError("nested workflow does not resolve")
                visit(target)
        active.remove(name)
        complete.add(name)

    for name in ir.workflows:
        visit(name)


def execution_workflows(ir: DryvIR, roots: Iterable[str]) -> set[str]:
    """Nested calls share the coordinator and its durability requirements."""
    reachable = set(roots)
    pending = list(reachable)
    while pending:
        ref = pending.pop()
        workflow = ir.workflows.get(ref.removeprefix("#/workflows/"))
        if workflow is None:
            raise ValueError(f"unknown execution workflow {ref}")
        for step in workflow.steps.values():
            if isinstance(step, WorkflowStep) and step.workflow.ref not in reachable:
                reachable.add(step.workflow.ref)
                pending.append(step.workflow.ref)
    return reachable


def _reachable(start: str, edges: dict[str, list[str]], *, skip: str) -> set[str]:
    seen: set[str] = set()
    pending = [start]
    while pending:
        node = pending.pop()
        if node != skip and node not in seen:
            seen.add(node)
            pending.extend(edges.get(node, []))
    return seen


def _validate_wait(
    ref: str, start: str, name: str, step: WaitStep, edges: dict[str, list[str]], durable: bool
) -> None:
    if durable and not step.correlation:
        raise ValueError(f"{ref}: durable waits require explicit correlation")
    paths: set[tuple[str, ...]] = set()
    for key in step.correlation:
        path = tuple(key.event_path)
        if path in paths:
            raise ValueError(f"{ref}: duplicate wait correlation field")
        paths.add(path)
        if key.source.kind == "workflow-input":
            continue
        producer = key.source.step
        # If any path bypasses the producer the key may be absent at registration.
        if (
            producer.ref != ref
            or producer.step == name
            or producer.step not in _reachable(start, edges, skip=name)
            or name in _reachable(start, edges, skip=producer.step)
        ):
            raise ValueError(f"{ref}: correlation key must be available before wait {name}")


def validate_structure(ref: str, workflow: object, *, durable: bool = False) -> None:
    if not isinstance(workflow, Workflow):
        raise ValueError("expected canonical workflow")
    edges: dict[str, list[str]] = {}
    for edge in workflow.transitions:
        edges.setdefault(edge.from_ref.step, []).append(edge.to.step)
    for name, step in workflow.steps.items():
        if isinstance(step, WaitStep):
            _validate_wait(ref, workflow.start.step, name, step, edges, durable)
        elif isinstance(step, ForkStep):
            join = workflow.steps.get(step.join.step)
            if (
                step.join.ref != ref
                or not isinstance(join, JoinStep)
                or join.fork.step != name
                or join.fork.ref != ref
            ):
                raise ValueError("fork/join references must be reciprocal within their workflow")
            branches = edges.get(name, [])
            if len(branches) < 2 or len(set(branches)) != len(branches):
                raise ValueError("forks require at least two distinct branch targets")
            regions: list[set[str]] = []
            for branch in branches:
                region: set[str] = set()
                reached_join = False
                pending = [branch]
                while pending:
                    current = pending.pop()
                    if current == step.join.step:
                        reached_join = True
                        continue
                    if current in region:
                        continue
                    if current == name or current not in workflow.steps:
                        raise ValueError(
                            "fork branches cannot reenter their fork or reference missing nodes"
                        )
                    region.add(current)
                    targets = edges.get(current, [])
                    if not targets:
                        raise ValueError("every fork branch must terminate at its paired join")
                    pending.extend(targets)
                if not reached_join:
                    raise ValueError("every fork branch must reach its paired join")
                if any(region & prior for prior in regions):
                    raise ValueError("branches must not merge before their explicit join")
                regions.append(region)
            for binding in join.bindings:
                if join.mode == "all" and any(
                    edge.from_ref.step == name
                    and edge.to.step == binding.branch.step
                    and edge.when is not None
                    for edge in workflow.transitions
                ):
                    raise ValueError(
                        "all-join output cannot require a guarded branch that may be inactive"
                    )
                if binding.source.kind != "workflow-input" and (
                    binding.branch.step not in branches
                    or binding.source.step.step not in regions[branches.index(binding.branch.step)]
                ):
                    raise ValueError("join binding source must belong to its declared branch")
                if (
                    binding.branch.ref != ref
                    or binding.branch.step not in branches
                    or binding.target >= len(join.outputs)
                ):
                    raise ValueError("join bindings must target a declared branch and output")
            for index in range(len(join.outputs)):
                if join.mode == "first-success" and any(
                    sum(
                        item.target == index and item.branch.step == branch
                        for item in join.bindings
                    )
                    != 1
                    for branch in branches
                ):
                    raise ValueError(
                        "first-success joins require one output binding per branch and output"
                    )
                if join.mode == "all" and sum(item.target == index for item in join.bindings) != 1:
                    raise ValueError("all joins require one binding per output")
        elif isinstance(step, JoinStep):
            fork = workflow.steps.get(step.fork.step)
            if step.fork.ref != ref or not isinstance(fork, ForkStep) or fork.join.step != name:
                raise ValueError("join requires a reciprocal fork")
