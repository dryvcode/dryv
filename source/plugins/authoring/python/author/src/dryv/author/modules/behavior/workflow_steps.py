"""Sequential workflow declarations lower to the same explicit graph as the step API."""

from __future__ import annotations

from typing import TypeVar

from dryv.author.contracts import DeclarationIdentity, DurationState
from dryv.author.modules.behavior.behavior import DurationInput, _duration
from dryv.author.modules.behavior.events import Event
from dryv.author.modules.behavior.operations import Operation
from dryv.author.modules.behavior.workflows import Call, FlowValue, Port, Step, Wait, Workflow
from dryv.author.modules.foundation.core import AuthoringError

T = TypeVar("T")
P = TypeVar("P")
Q = TypeVar("Q")
U = TypeVar("U")
V = TypeVar("V")


def days(value: int) -> DurationState:
    """An elapsed duration of 24 hours per day."""
    return DurationState(_duration(value, "days").seconds * 86_400)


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
        self, event: Event[T], *, most: DurationInput | None = None, name: str | None = None
    ) -> Wait[T]:
        step = Wait(event, timeout=most)
        self._append(step, event.reference().ref().identity, name)
        return step

    def _finish(self) -> None:
        if self._previous is None:
            raise AuthoringError("A workflow needs at least one step")
        for step in self._workflow._steps:
            if isinstance(step, Wait) and not step.correlations:
                raise AuthoringError(f"Wait {step.name} needs an explicit match")
