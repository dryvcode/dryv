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
        if (
            connection is not None
            and declared_backend is not None
            and connection.driver != declared_backend.backend
        ):
            raise PlanningError(
                "pack.backend.mismatch",
                f"pack {document.key} does not implement store driver {connection.driver}",
            )
    bound_operations: set[str] = set()
    selected = {item.identity.ref for item in indexes.selection.for_subject("operation")}
    for implementation in activation.implementations:
        if implementation.operation.ref in bound_operations:
            raise PlanningError("operation.implementation.duplicate", implementation.operation.ref)
        bound_operations.add(implementation.operation.ref)
        if implementation.operation.ref.removeprefix("#/operations/") not in indexes.ir.operations:
            raise PlanningError("operation.implementation.missing", implementation.operation.ref)
        ref = implementation.operation.ref
        if implementation.role is not None and (
            implementation.role not in document.capabilities.extensions or ref not in selected
        ):
            raise PlanningError(
                "operation.implementation.unsupported",
                f"{document.key}: select {ref} and a pack that supports {implementation.role}",
            )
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
