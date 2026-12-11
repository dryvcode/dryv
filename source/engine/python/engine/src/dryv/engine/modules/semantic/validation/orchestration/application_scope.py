from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation.common import _child, _error, _require
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _validate_application_scopes(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, application in ir.applications.items():
        path = _child("#/applications", name)
        for index, operation in enumerate(application.provides):
            diagnostics.extend(
                _require(
                    operation,
                    ir.operations,
                    registry_name="operations",
                    kind="operation",
                    code="ir.application.operation_missing",
                    path=_child(path, "provides", str(index)),
                )
            )
        providers: dict[str, str] = {}
        for index, connection in enumerate(application.consumes):
            connection_path = _child(path, "consumes", str(index))
            diagnostics.extend(
                _require(
                    connection.application,
                    ir.applications,
                    registry_name="applications",
                    kind="application",
                    code="ir.application.provider_missing",
                    path=connection_path,
                )
            )
            diagnostics.extend(
                _require(
                    connection.operation,
                    ir.operations,
                    registry_name="operations",
                    kind="operation",
                    code="ir.application.operation_missing",
                    path=connection_path,
                )
            )
            provider = ir.applications.get(
                connection.application.ref.removeprefix("#/applications/")
            )
            if provider is not None and connection.operation.ref not in {
                ref.ref for ref in provider.provides
            }:
                diagnostics.append(
                    _error(
                        "ir.application.operation_not_provided",
                        f"{connection.application.ref} does not provide {connection.operation.ref}",
                        connection_path,
                    )
                )
            prior = providers.get(connection.operation.ref)
            if prior is not None and prior != connection.application.ref:
                diagnostics.append(
                    _error(
                        "ir.application.ambiguous_provider",
                        f"operation {connection.operation.ref} has multiple providers in this application",
                        connection_path,
                    )
                )
            providers[connection.operation.ref] = connection.application.ref
        for index, group in enumerate(application.groups):
            diagnostics.extend(
                _require(
                    group,
                    ir.groups,
                    registry_name="groups",
                    kind="group",
                    code="ir.group.unresolved_reference",
                    path=_child(path, "groups", str(index)),
                )
            )
        for index, policy in enumerate(application.policies):
            diagnostics.extend(
                _require(
                    policy,
                    ir.policies,
                    registry_name="policies",
                    kind="policy",
                    code="ir.policy.unresolved_reference",
                    path=_child(path, "policies", str(index)),
                )
            )
    return diagnostics
