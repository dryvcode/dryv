from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.contracts.semantic.composition.application import Application

from .session import ProjectionSession
from .session_error import ContextProjectionError


def active_application(session: ProjectionSession) -> tuple[str, Application]:
    activation = session.usage.application_for_pack(session.pack.activation)
    if activation is not None:
        name = activation.application.ref.removeprefix("#/applications/")
        application = session.ir.applications.get(name)
        if application is None:
            raise ContextProjectionError(
                "context.projection.application_missing",
                f"active application {name!r} is unavailable",
            )
        return name, application
    if len(session.ir.applications) == 1:
        return next(iter(session.ir.applications.items()))
    names = ", ".join(sorted(session.ir.applications)) or "none"
    raise ContextProjectionError(
        "context.projection.application_ambiguous",
        "application context requires an explicit application activation when several applications "
        f"exist: pack {session.pack.activation!r} reads the application, and the IR declares {names}. "
        "Activate the pack under one of them (dryv.yaml `applications.<name>.packs`, or --app in the CLI).",
    )


def operation_application(session: ProjectionSession, operation: Operation) -> Application:
    name, application = active_application(session)
    identity = next(
        (
            f"#/operations/{key}"
            for key, value in session.ir.operations.items()
            if value is operation
        ),
        None,
    )
    activation = session.usage.packs[session.pack.activation]
    side = activation.operations
    providers = set()
    if side != "consumed" and (
        any(item.ref == identity for item in application.provides)
        or any(item.operation.ref == identity for item in application.relays or ())
    ):
        providers.add(name)
    if side != "provided":
        providers.update(
            binding.application.ref.removeprefix("#/applications/")
            for binding in application.consumes
            if binding.operation.ref == identity
        )
    if len(providers) > 1:
        raise ContextProjectionError(
            "context.projection.application_ambiguous",
            f"operation {identity!r} has several HTTP providers; select provided or consumed operations explicitly",
        )
    if providers:
        return session.ir.applications[next(iter(providers))]
    return application
