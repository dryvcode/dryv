from __future__ import annotations

from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.contracts.generation.usage.packs import PackActivation
from dryv.engine.modules.generation.planning.models import PlanningError
from dryv.engine.modules.generation.planning.selection.index import SemanticIndexes


def validate_operation_bindings(
    entrypoint: DryvUsage, activation: PackActivation, document: DryvPack, indexes: SemanticIndexes
) -> None:
    if activation.store is not None:
        connection = entrypoint.stores.get(activation.store.ref.removeprefix("#/stores/"))
        declared_backend = document.capabilities.backend
        if connection is not None and connection.driver != (
            declared_backend.backend if declared_backend else "postgresql"
        ):
            raise PlanningError(
                "pack.backend.mismatch",
                f"pack {document.key} does not implement store driver {connection.driver}",
            )
    bound_operations: set[str] = set()
    for implementation in activation.implementations:
        if implementation.operation.ref in bound_operations:
            raise PlanningError("operation.implementation.duplicate", implementation.operation.ref)
        bound_operations.add(implementation.operation.ref)
        if implementation.operation.ref.removeprefix("#/operations/") not in indexes.ir.operations:
            raise PlanningError("operation.implementation.missing", implementation.operation.ref)
        if implementation.target != "application" and (
            document.capabilities.backend is None
            or implementation.target not in document.capabilities.backend.routines
        ):
            raise PlanningError(
                "operation.implementation.unsupported",
                f"pack {document.key} cannot provide {implementation.target} for {implementation.operation.ref}",
            )

    for implementation in activation.implementations:
        if implementation.target != "application" and not implementation.provided:
            from dryv.engine.modules.generation.persistence.capabilities import (
                validate_native_plan,
            )
            from dryv.engine.modules.generation.persistence.planning import persistence_plan

            name = implementation.operation.ref.removeprefix("#/operations/")
            try:
                from dryv.engine.modules.generation.persistence.bindings import (
                    bind_implementations,
                )

                validate_native_plan(
                    bind_implementations(
                        persistence_plan(indexes.ir, name, indexes.ir.operations[name]),
                        activation.implementations,
                        root=False,
                    )
                )
            except ValueError as error:
                raise PlanningError("operation.implementation.unsupported", str(error)) from error
