"""Slot bindings between activated packs (decision 0014)."""

from __future__ import annotations

from collections.abc import Mapping

from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.modules.generation.planning.models import PlanningError


def validate_bindings(usage: DryvUsage, manifests: Mapping[str, DryvPack]) -> None:
    """Check every activation's `bind` against the packs' `needs` and `provides`.

    ``manifests`` holds the enabled activations only, keyed by activation name.
    """

    for name, manifest in sorted(manifests.items()):
        activation = usage.packs[name]
        for slot, reference in sorted(activation.bind.items()):
            if slot not in manifest.needs:
                raise PlanningError(
                    "usage.bind.unexpected",
                    f"pack {name!r} binds slot {slot!r}, but its manifest doesn't need it",
                    source="usage",
                )
            provider = reference.name
            if provider == name:
                raise PlanningError(
                    "usage.bind.self",
                    f"pack {name!r} cannot fill its own slot {slot!r}",
                    source="usage",
                )
            provider_manifest = manifests.get(provider)
            if provider_manifest is None:
                raise PlanningError(
                    "usage.bind.unknown_pack",
                    f"pack {name!r} binds slot {slot!r} to {provider!r}, "
                    "which isn't an enabled pack in dryv.yaml",
                    source="usage",
                )
            if slot not in provider_manifest.provides:
                raise PlanningError(
                    "usage.bind.slot_not_provided",
                    f"pack {name!r} binds slot {slot!r} to {provider!r}, "
                    f"but {provider_manifest.key!r} doesn't provide it",
                    source="usage",
                )
        for slot, need in sorted(manifest.needs.items()):
            if need.required and slot not in activation.bind:
                raise PlanningError(
                    "usage.bind.missing",
                    f"pack {name!r} needs slot {slot!r}; bind it to a pack that provides it",
                    source="usage",
                )
    _reject_cycles(usage, manifests)


def binding_order(usage: DryvUsage, manifests: Mapping[str, DryvPack]) -> tuple[str, ...]:
    """Activation names with every provider before its consumers, ties broken by name."""

    remaining = set(manifests)
    ordered: list[str] = []
    while remaining:
        ready = sorted(
            name
            for name in remaining
            if all(reference.name not in remaining for reference in usage.packs[name].bind.values())
        )
        if not ready:
            raise PlanningError(
                "planner.bind.cycle",
                f"packs {', '.join(sorted(remaining))} bind each other in a cycle",
                source="usage",
            )
        ordered.extend(ready)
        remaining.difference_update(ready)
    return tuple(ordered)


def _reject_cycles(usage: DryvUsage, manifests: Mapping[str, DryvPack]) -> None:
    binding_order(usage, manifests)
