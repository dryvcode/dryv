"""Sequential workflow declarations lower to the same explicit graph as the step API."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal, TypeVar

from dryv.author.contracts import DeclarationIdentity, DurationState
from dryv.author.modules.behavior.behavior import DurationInput, _duration
from dryv.author.modules.behavior.events import Event
from dryv.author.modules.behavior.operations import Operation
from dryv.author.modules.behavior.workflows import (
    Call,
    FlowValue,
    Fork,
    Join,
    Port,
    Step,
    Wait,
    Workflow,
)
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.schema.fields import Field

T = TypeVar("T")
P = TypeVar("P")
Q = TypeVar("Q")
U = TypeVar("U")
V = TypeVar("V")


def days(value: int) -> DurationState:
    """An elapsed duration of 24 hours per day."""
    return DurationState(_duration(value, "days").seconds * 86_400)


@dataclass(frozen=True)
class Waiting:
    """A reusable wait: the event and its longest duration, kept apart from any one workflow.

    `REVIEW = Waiting(ReleaseApproved, most=days(3))`, then `flow.wait(REVIEW, match=[...])` in
    each workflow. Every use builds its own step and its own correlations.
    """

    event: Event[object]
    most: DurationInput | None = None

    def __post_init__(self) -> None:
        if self.most is not None:
            _duration(self.most, "wait duration")


@dataclass(frozen=True)
class Parallel:
    """The fork and join around independent calls, and the calls between them."""

    fork: Fork
    join: Join
    branches: tuple[Call, ...]


class Flow:
    def __init__(self, workflow: Workflow, names: dict[DeclarationIdentity, str]) -> None:
        self._workflow = workflow
        self._names = names
        self._previous: Step | None = None

    def input(self, port: Port[T]) -> FlowValue[T]:
        return self._workflow.input(port)

    def output(self, port: Port[T], source: FlowValue[T]) -> None:
        self._workflow.output(port, source)

    def _append(self, step: Step, identity: DeclarationIdentity, name: str | None) -> None:
        key = self._names.get(identity) if name is None else name
        if not key or not key.strip():
            raise AuthoringError("Give this workflow step a name in the declaring group")
        self._workflow.step(key, step)
        if self._previous is None:
            self._workflow.start(step)
        else:
            self._workflow.transition(self._previous, step)
        self._previous = step

    def call(
        self,
        operation: Operation[P, Q] | Call,
        *,
        undo: Operation[U, V] | Call | None = None,
        name: str | None = None,
    ) -> Call:
        step = operation if isinstance(operation, Call) else Call(operation)
        if undo is not None:
            step.compensate(undo if isinstance(undo, Call) else Call(undo))
        self._append(step, step.operation.identity, name)
        if step.compensation is not None:
            self._workflow.on_failure("compensate").on_cancel("compensate")
        return step

    def wait(
        self,
        event: Event[T] | Waiting,
        *,
        match: Iterable[tuple[Field[object], FlowValue[object]]] = (),
        most: DurationInput | None = None,
        name: str | None = None,
    ) -> Wait[T]:
        """Wait for an event. `match` pairs each payload field with the value it must equal."""
        if isinstance(event, Waiting):
            source: Event[Any] = event.event
            limit = most if most is not None else event.most
        else:
            source = event
            limit = most
        step = Wait(source, timeout=limit)
        for field, value in match:
            step.match(field, value)
        self._append(step, source.reference().ref().identity, name)
        return step

    def parallel(
        self,
        *branches: Call,
        mode: Literal["all"] = "all",
        names: tuple[str, ...] = (),
        name: str | None = None,
    ) -> Parallel:
        """Run independent calls concurrently and continue when all have finished.

        Branches are built before they enter the graph, so none of them is registered ahead of
        its siblings. Pass `Call(operation)` values, not results of `flow.call`.
        """
        if mode != "all":
            raise AuthoringError(
                "flow.parallel joins every branch; build a first-success race "
                "with an explicit Fork and Join"
            )
        if len(branches) < 2:
            raise AuthoringError("parallel needs at least two independent calls")
        if names and len(names) != len(branches):
            raise AuthoringError("give a name for every parallel branch or none")
        if any(not isinstance(branch, Call) for branch in branches):
            raise AuthoringError("parallel takes unregistered Call values")
        if any(branch.owner is not None for branch in branches):
            raise AuthoringError(
                "A call already registered in sequence cannot also run in parallel"
            )
        join = Join(mode="all")
        fork = Fork(join)
        stem = name or f"parallel_{len(self._workflow._steps)}"
        self._workflow.step(f"{stem}_fork", fork)
        if self._previous is None:
            self._workflow.start(fork)
        else:
            self._workflow.transition(self._previous, fork)
        for index, branch in enumerate(branches):
            key = names[index] if names else self._names.get(branch.operation.identity)
            if not key or not key.strip():
                raise AuthoringError("Give each parallel branch a name in the declaring group")
            self._workflow.step(key, branch)
            self._workflow.transition(fork, branch)
        self._workflow.step(f"{stem}_join", join)
        for branch in branches:
            self._workflow.transition(branch, join)
        if any(branch.compensation is not None for branch in branches):
            self._workflow.on_failure("compensate").on_cancel("compensate")
        self._previous = join
        return Parallel(fork, join, branches)

    def _finish(self) -> None:
        if self._previous is None:
            raise AuthoringError("A workflow needs at least one step")
        for step in self._workflow._steps:
            if isinstance(step, Wait) and not step.correlations:
                raise AuthoringError(f"Wait {step.name} needs an explicit match")
