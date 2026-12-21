from __future__ import annotations

from collections.abc import Mapping
from pathlib import PurePosixPath

from dryv.engine.contracts.generation.packs import DryvPack, PackInputDeclaration, PackInputValue
from dryv.engine.contracts.generation.usage import DryvUsage, PackActivation, UsageValue
from dryv.engine.contracts.generation.usage.build import CodeDestinationRef
from dryv.engine.modules.generation.planning.models import (
    DestinationRoots,
    PlanningError,
    ResolvedInputValue,
    ResolvedPackInput,
)


def _validated_input_value(
    value: UsageValue | PackInputValue,
    declaration: PackInputDeclaration,
) -> PackInputValue:
    input_type = declaration.type

    if input_type == "string":
        if isinstance(value, str):
            return value
    elif input_type == "number":
        if not isinstance(value, bool) and isinstance(value, (int, float)):
            return value
    elif input_type == "boolean":
        if isinstance(value, bool):
            return value
    elif isinstance(value, list):
        if input_type == "string[]":
            strings: list[str] = []
            for item in value:
                if not isinstance(item, str):
                    break
                strings.append(item)
            else:
                return strings
        elif input_type == "number[]":
            numbers: list[int | float] = []
            for item in value:
                if isinstance(item, bool) or not isinstance(item, (int, float)):
                    break
                numbers.append(item)
            else:
                return numbers
        elif input_type == "boolean[]":
            booleans: list[bool] = []
            for item in value:
                if not isinstance(item, bool):
                    break
                booleans.append(item)
            else:
                return booleans

    raise PlanningError(
        "pack.inputs.type_mismatch",
        f"pack input does not match declared type {declaration.type!r}",
    )


def _resolve_inputs(
    declarations: Mapping[str, PackInputDeclaration],
    supplied: Mapping[str, UsageValue],
) -> dict[str, PackInputValue]:
    unknown = sorted(set(supplied) - set(declarations))
    if unknown:
        raise PlanningError(
            "pack.inputs.unknown",
            f"pack received undeclared inputs: {', '.join(unknown)}",
        )

    resolved: dict[str, PackInputValue] = {}
    for name, declaration in sorted(declarations.items()):
        if name in supplied:
            raw_value: UsageValue | PackInputValue = supplied[name]
        elif declaration.default is not None:
            raw_value = declaration.default
        elif declaration.required:
            raise PlanningError(
                "pack.inputs.missing",
                f"required pack input {name!r} was not supplied",
            )
        else:
            continue
        try:
            value = _validated_input_value(raw_value, declaration)
        except PlanningError as exc:
            raise PlanningError(
                exc.code,
                f"pack input {name!r} does not match declared type {declaration.type!r}",
            ) from exc
        if declaration.allowed is not None and value not in declaration.allowed:
            raise PlanningError(
                "pack.inputs.allowed",
                f"pack input {name!r} must be one of the allowed values",
            )
        resolved[name] = value
    return resolved


def _resolve_destination_root(
    usage: DryvUsage,
    activation: PackActivation,
) -> str:
    name = activation.destination.ref.removeprefix("#/destinations/")
    destination = usage.destinations.code.get(name)
    if destination is None:
        raise PlanningError(
            "usage.destination.unresolved",
            f"pack references missing code destination {name!r}",
            source="usage",
        )
    if not activation.destination.root:
        return destination.path
    return str(PurePosixPath(destination.path, *activation.destination.root))


def _code_destination_root(usage: DryvUsage, ref: CodeDestinationRef) -> tuple[str, str]:
    name = ref.ref.removeprefix("#/destinations/")
    destination = usage.destinations.code.get(name)
    if destination is None:
        raise PlanningError(
            "usage.destination.unresolved",
            f"pack references missing code destination {name!r}",
            source="usage",
        )
    if not ref.root:
        return name, destination.path
    return name, str(PurePosixPath(destination.path, *ref.root))


def declared_output_slots(pack: DryvPack) -> set[str]:
    return {
        template.output.destination
        for template in pack.templates.values()
        if template.output is not None and template.output.destination is not None
    }


def _resolve_destination_roots(
    usage: DryvUsage,
    activation_key: str,
    activation: PackActivation,
    pack: DryvPack,
) -> DestinationRoots:
    """The activation's default destination plus every output slot its templates name."""
    declared = declared_output_slots(pack)
    mapped = set(activation.destinations)
    unknown = sorted(mapped - declared)
    if unknown:
        raise PlanningError(
            "usage.pack.destinations.unknown",
            f"pack {activation_key!r} maps output slot {unknown[0]!r}, which no template declares",
            source="usage",
        )
    missing = sorted(declared - mapped)
    if missing:
        raise PlanningError(
            "usage.pack.destinations.missing",
            (
                f"pack {activation_key!r} has templates that write to output slot "
                f"{missing[0]!r}; map it with destinations.{missing[0]}"
            ),
            source="usage",
        )
    default_name, default_root = _code_destination_root(usage, activation.destination)
    return DestinationRoots(
        default_name=default_name,
        default_root=default_root,
        slots={
            slot: _code_destination_root(usage, ref)
            for slot, ref in sorted(activation.destinations.items())
        },
    )


def _freeze_input_value(value: PackInputValue) -> ResolvedInputValue:
    if isinstance(value, list):
        if not value:
            return ()
        if isinstance(value[0], str):
            return tuple(item for item in value if isinstance(item, str))
        if isinstance(value[0], bool):
            return tuple(item for item in value if isinstance(item, bool))
        return tuple(
            item for item in value if not isinstance(item, bool) and isinstance(item, (int, float))
        )
    return value


def _resolved_pack_inputs(
    declarations: Mapping[str, PackInputDeclaration],
    supplied: Mapping[str, UsageValue],
) -> tuple[ResolvedPackInput, ...]:
    resolved = _resolve_inputs(declarations, supplied)
    return tuple(
        ResolvedPackInput(name=name, value=_freeze_input_value(value))
        for name, value in sorted(resolved.items())
    )
