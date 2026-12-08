"""Compile a typed author snapshot into canonical, Runtime-validated IR."""

from __future__ import annotations

from typing import TYPE_CHECKING

from dryv.author.contracts import AuthorState
from dryv.author.contracts.root import CompilationRoot

if TYPE_CHECKING:
    from dryv.engine.contracts.semantic import DryvIR

from dryv.compiler.compatibility import validate_author_compatibility
from dryv.compiler.modules.resolution.index import AuthoringValidationError, RegistryIndex

from .encode import Encoder, JsonValue

_PROPERTY_REGISTRIES = (
    "primitives",
    "enums",
    "composites",
    "literals",
    "unions",
    "records",
    "tuples",
    "generics",
    "temporal",
)


def compile_document(state: AuthorState) -> dict[str, JsonValue]:
    """Canonical Runtime IR JSON for one author snapshot (before Runtime validation)."""

    index = RegistryIndex(state)
    encoder = Encoder(index)
    registries: dict[str, dict[str, JsonValue]] = {}
    for item in state.declarations:
        registries.setdefault(item.registry, {})[f"{item.group}.{item.name}"] = encoder.encode(
            item.state
        )
    info: dict[str, JsonValue] = {"title": state.info.title, "version": state.info.version}
    if state.info.description is not None:
        info["description"] = state.info.description
    applications = dict(registries.pop("applications", {}))
    for app in state.root_applications:
        if app.name in applications:
            raise AuthoringValidationError(f"duplicate application identity: {app.name}")
        applications[app.name] = encoder.encode(app.state)
    document: dict[str, JsonValue] = {
        "version": "dryv.ir/v1alpha1",
        "key": state.key,
        "info": info,
        "groups": {group.name: encoder.encode(group.state) for group in state.groups},
        "properties": {name: registries.pop(name, {}) for name in _PROPERTY_REGISTRIES},
        "applications": applications,
        "stores": {name: encoder.encode(store) for name, store in state.stores.items()},
    }
    for registry, values in registries.items():
        document[registry] = values
    return document


def compile_ir(state: AuthorState) -> DryvIR:
    """Compile and validate with a locally installed engine (tests and local checks).

    The published compiler doesn't depend on the engine: it streams `compile_document`
    output and the hosted API validates it. This helper needs the `dryv` package installed.
    """

    from dryv.engine.contracts.semantic import DryvIR
    from dryv.engine.modules.semantic.validation import validate_runtime_ir
    from pydantic import ValidationError

    try:
        ir = DryvIR.model_validate(compile_document(state))
    except ValidationError as exc:
        raise AuthoringValidationError(
            f"compiled Runtime IR does not match its contract: {exc}"
        ) from exc
    validation = validate_runtime_ir(ir)
    if not validation.valid:
        details = "; ".join(
            f"{diagnostic.code} at {diagnostic.path}: {diagnostic.message}"
            for diagnostic in validation.diagnostics
        )
        raise AuthoringValidationError(f"compiled Runtime IR is invalid: {details}")
    return ir


def compile_app(app: CompilationRoot) -> DryvIR:
    """Compile one app created with the matching dryv-author SDK."""

    validate_author_compatibility()
    return compile_ir(app.snapshot())
