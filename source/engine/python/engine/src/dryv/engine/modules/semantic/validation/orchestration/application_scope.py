from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.composition.application import ApplicationRelay
from dryv.engine.modules.semantic.operations import operation_input_fields
from dryv.engine.modules.semantic.validation.common import _child, _error, _require
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _validate_relay_terms(
    ir: DryvIR, relay: ApplicationRelay, location: str
) -> list[RuntimeIRDiagnostic]:
    """A relay keeps the target's approval exact and states whether it carries streams."""
    target = ir.operations.get(relay.operation.ref.removeprefix("#/operations/"))
    if target is None:
        return []
    diagnostics: list[RuntimeIRDiagnostic] = []
    approval = target.execution.approval
    if relay.approvals is not None and not approval:
        diagnostics.append(
            _error(
                "ir.application.relay_approval_unneeded",
                "the target declares no approval for the relay to keep exact",
                _child(location, "approvals"),
            )
        )
    if relay.expiry is not None:
        limit = target.execution.expiry
        if not approval or (limit is not None and relay.expiry.seconds > limit.seconds):
            diagnostics.append(
                _error(
                    "ir.application.relay_expiry_invalid",
                    "a relay expiry needs an approving target and cannot outlast the target's",
                    _child(location, "expiry"),
                )
            )
    streams = target.output is not None and target.output.stream is True
    streams = streams or any(item.stream for item in operation_input_fields(ir, target))
    if streams and not relay.streams:
        diagnostics.append(
            _error(
                "ir.application.relay_stream_unsupported",
                "the target streams, so the relay declares streams",
                _child(location, "streams"),
            )
        )
    return diagnostics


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
        handled = {item.ref for item in application.provides}
        for index, relay in enumerate(application.relays or ()):
            location = _child(path, "relays", str(index))
            target = ir.applications.get(relay.application.ref.removeprefix("#/applications/"))
            if (
                target is None
                or target is application
                or relay.operation.ref not in {item.ref for item in target.provides}
                or relay.operation.ref in handled
            ):
                diagnostics.append(
                    _error(
                        "ir.application.relay_target_invalid",
                        "a relay names one other application that directly provides the operation; "
                        "an operation cannot have multiple handlers",
                        location,
                    )
                )
            handled.add(relay.operation.ref)
            diagnostics.extend(_validate_relay_terms(ir, relay, location))
            policies = [
                ir.policies.get(item.ref.removeprefix("#/policies/")) for item in relay.policies
            ]
            if any(item is None for item in policies) or not any(
                item is not None and item.role == "authorization" for item in policies
            ):
                diagnostics.append(
                    _error(
                        "ir.application.relay_policy_invalid",
                        "all relay policies must resolve and at least one must grant authorization",
                        _child(location, "policies"),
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
            } | {item.operation.ref for item in provider.relays or ()}:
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
