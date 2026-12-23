"""Validate the selected HTTP wire types and outcome dispatch before rendering."""

from __future__ import annotations

from collections.abc import Mapping

from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.contracts.generation.packs.slots import SlotName
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.contracts.semantic import Operation
from dryv.engine.modules.generation.planning.models import PlanningError
from dryv.engine.modules.generation.planning.selection import SemanticIndexes


def check_http_responses(
    usage: DryvUsage, name: str, manifests: Mapping[str, DryvPack], indexes: SemanticIndexes
) -> None:
    pack = manifests[name]
    activation = usage.packs[name]
    shared = pack.capabilities.shared_http_types
    if shared:
        key = shared.ref.removeprefix("#/inputs/")
        package = activation.inputs.get(key, pack.inputs[key].default)
        if package:
            slots: tuple[SlotName, ...] = ("schema.types", "property.types", "property.enum.types")
            for slot in slots:
                provider_binding = activation.bind.get(slot)
                source = provider_binding.ref.removeprefix("#/packs/") if provider_binding else ""
                provider = manifests.get(source)
                if not provider or not provider.package or not provider.capabilities.http_types:
                    raise PlanningError(
                        "http.types.missing", f"{name}: bind {slot} to an HTTP types provider"
                    )
                config = usage.packs[source]
                identity = provider.package.name.ref.removeprefix("#/inputs/")
                flag = provider.capabilities.http_types.ref.removeprefix("#/inputs/")
                if (
                    config.inputs.get(identity, provider.inputs[identity].default) != package
                    or config.inputs.get(flag, provider.inputs[flag].default) is not True
                    or usage.pack_authoring_source_name(config)
                    != usage.pack_authoring_source_name(activation)
                ):
                    raise PlanningError(
                        "http.types.mismatch",
                        f"{name}: {slot} requires {package} with HTTP types from the same source",
                    )
            if len({activation.bind[slot].ref for slot in slots}) > 1:
                raise PlanningError("http.types.mismatch", f"{name}: use one HTTP types provider")
    if "response-variants" not in pack.capabilities.security:
        return
    for item in indexes.selection.for_subject("operation"):
        operation = item.item
        if not isinstance(operation, Operation):
            continue
        http = operation.facets.http
        if not http or not any(output.member for output in http.outputs):
            continue
        label = f"{name} {item.identity.ref}"
        if shared and not activation.inputs.get(
            shared.ref.removeprefix("#/inputs/"),
            pack.inputs[shared.ref.removeprefix("#/inputs/")].default,
        ):
            raise PlanningError(
                "http.types.missing", f"{label}: configure {shared.ref} for outcomes"
            )
        output = operation.output
        if not output or output.stream or output.array is not None or http.issue or http.clear:
            raise PlanningError(
                "http.outcome.unsupported",
                f"{label}: expected a scalar union without cookie changes",
            )
        union = indexes.ir.properties.unions.get(
            output.value.ref.removeprefix("#/properties/unions/")
        )
        for binding in http.outputs:
            member = union.members.get(binding.member) if union and binding.member else None
            answer = binding.response
            formats = answer.representations
            if (
                member is None
                or member.root.kind != "reference"
                or not member.root.ref.startswith("#/schemas/")
                or answer.file
                or answer.entity_tag
                or answer.exclude
                or answer.paging == "link-header"
                or (
                    formats
                    and (len(formats) != 1 or formats[0].kind != "json" or formats[0].media_type)
                )
            ):
                raise PlanningError(
                    "http.outcome.unsupported",
                    f"{label} {binding.member}: use a schema member with JSON or an empty body and declared headers",
                )
