"""Apply explicitly selected implementations without changing authored behavior."""

from __future__ import annotations

from dryv.engine.contracts.generation.context.persistence import (
    NativeOperationPlan,
    PersistencePlan,
    TransactionStepPlan,
)
from dryv.engine.contracts.generation.usage.packs import OperationImplementationBinding


def bind_implementations(
    plan: PersistencePlan, bindings: list[OperationImplementationBinding], *, root: bool = True
) -> PersistencePlan:
    extension = next((item.role for item in bindings if item.operation.ref == plan.operation), None)
    if extension and not root:
        raise ValueError(f"{plan.operation}: nested execution cannot invoke a {extension} adapter")
    native = plan.native
    atomic = plan.atomic
    binding = next(
        (
            item
            for item in bindings
            if item.operation.ref == plan.operation and item.target != "application"
        ),
        None,
    )
    if binding is not None and (root or binding.provided):
        assert (
            binding.name is not None
            and binding.namespace is not None
            and binding.target in ("function", "procedure")
        )
        native = NativeOperationPlan(
            namespace=binding.namespace, name=binding.name, kind=binding.target
        )
    if plan.atomic is not None:

        def steps(items: list[TransactionStepPlan]) -> list[TransactionStepPlan]:
            return [
                item.model_copy(
                    update={
                        "operation": item.operation
                        if item.operation is None or item.definition.kind != "call"
                        else bind_implementations(item.operation, bindings, root=False),
                        "steps": steps(item.steps),
                        "otherwise": steps(item.otherwise),
                    }
                )
                for item in items
            ]

        atomic = plan.atomic.model_copy(update={"steps": steps(plan.atomic.steps)})
    hooks = [
        hook.model_copy(
            update={"operation": bind_implementations(hook.operation, bindings, root=False)}
        )
        for hook in plan.hooks
    ]
    return plan.model_copy(
        update={"extension": extension, "native": native, "atomic": atomic, "hooks": hooks}
    )
