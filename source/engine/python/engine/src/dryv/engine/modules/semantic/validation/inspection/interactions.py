from __future__ import annotations

import json

from dryv.engine.contracts.semantic import (
    CollectPart,
    Dependency,
    DryvIR,
    HttpFacet,
    InvokePart,
    OperationPortRef,
    PresentPart,
)


def _port_target(ref: object) -> str:
    target = getattr(ref, "ref", "")
    direction = getattr(ref, "direction", "")
    if isinstance(ref, OperationPortRef):
        # Operations: the output, the whole input, or one named input field.
        return f"{target}::{direction}" + (f".{ref.field}" if ref.field else "")
    index = getattr(ref, "index", -1)
    return f"{target}::{direction}[{index}]"


def _port_path_target(ref: object, path: list[str]) -> str:
    encoded_path = json.dumps(path, separators=(",", ":"), ensure_ascii=False)
    return f"{_port_target(ref)}::path{encoded_path}"


def _view_context_target(ref: object) -> str:
    target = getattr(ref, "ref", "")
    context = getattr(ref, "context", "")
    return f"{target}::context[{context}]"


def _inspect_interactions(ir: DryvIR, dependencies: list[Dependency]) -> None:
    for view_name, view in ir.views.items():
        view_ref = f"#/views/{view_name}"
        for context_name, reference in view.context.items():
            dependencies.append(
                Dependency(
                    source=f"{view_ref}/context/{context_name}",
                    target=reference.ref,
                    reason="type",
                )
            )

        for part_name, part in view.parts.items():
            part_ref = f"{view_ref}/parts/{part_name}"
            if isinstance(part, PresentPart):
                dependencies.append(
                    Dependency(
                        source=part_ref,
                        target=_port_target(part.source.port),
                        reason="binding",
                    )
                )
                for index, present_binding in enumerate(part.context or []):
                    binding_ref = f"{part_ref}/context/{index}"
                    dependencies.append(
                        Dependency(
                            source=binding_ref,
                            target=_port_target(present_binding.target),
                            reason="binding",
                        )
                    )
                    dependencies.append(
                        Dependency(
                            source=binding_ref,
                            target=_view_context_target(present_binding.source),
                            reason="binding",
                        )
                    )
                for index, selected in enumerate(part.source.select or []):
                    dependencies.append(
                        Dependency(
                            source=f"{part_ref}/source/select/{index}",
                            target=_port_path_target(part.source.port, selected),
                            reason="binding",
                        )
                    )
            elif isinstance(part, CollectPart):
                dependencies.append(
                    Dependency(
                        source=part_ref,
                        target=_port_target(part.target.port),
                        reason="binding",
                    )
                )
                for index, collected in enumerate(part.target.collect or []):
                    dependencies.append(
                        Dependency(
                            source=f"{part_ref}/target/collect/{index}",
                            target=_port_path_target(part.target.port, collected),
                            reason="binding",
                        )
                    )
                for index, collect_binding in enumerate(part.target.context or []):
                    binding_ref = f"{part_ref}/target/context/{index}"
                    dependencies.append(
                        Dependency(
                            source=binding_ref,
                            target=_port_path_target(part.target.port, collect_binding.path),
                            reason="binding",
                        )
                    )
                    dependencies.append(
                        Dependency(
                            source=binding_ref,
                            target=_view_context_target(collect_binding.source),
                            reason="binding",
                        )
                    )
            elif isinstance(part, InvokePart):
                dependencies.append(
                    Dependency(source=part_ref, target=part.operation.ref, reason="operation")
                )
                for index, invoke_binding in enumerate(part.context or []):
                    binding_ref = f"{part_ref}/context/{index}"
                    dependencies.append(
                        Dependency(
                            source=binding_ref,
                            target=_port_target(invoke_binding.target),
                            reason="binding",
                        )
                    )
                    dependencies.append(
                        Dependency(
                            source=binding_ref,
                            target=_view_context_target(invoke_binding.source),
                            reason="binding",
                        )
                    )

        for presentation_name, presentation in view.presentations.items():
            presentation_ref = f"{view_ref}/presentations/{presentation_name}"
            dependencies.append(
                Dependency(
                    source=presentation_ref,
                    target=presentation.surface.ref,
                    reason="composition",
                )
            )
            for peer in presentation.peers or []:
                dependencies.append(
                    Dependency(
                        source=presentation_ref,
                        target=peer.ref,
                        reason="composition",
                    )
                )

    for operation_name, operation in ir.operations.items():
        operation_ref = f"#/operations/{operation_name}"
        facets = operation.facets
        for facet_name, facet in (
            ("http", facets.http),
            ("websocket", facets.websocket),
            ("rpc", facets.rpc),
            ("schedule", facets.schedule),
        ):
            if facet is None:
                continue
            facet_ref = f"{operation_ref}/facets/{facet_name}"
            dependencies.append(Dependency(source=facet_ref, target=operation_ref, reason="facet"))
            if isinstance(facet, HttpFacet):
                for http_input_binding in facet.inputs:
                    dependencies.append(
                        Dependency(
                            source=facet_ref,
                            target=_port_target(http_input_binding.port),
                            reason="binding",
                        )
                    )
                for http_output_binding in facet.outputs:
                    dependencies.append(
                        Dependency(
                            source=facet_ref,
                            target=_port_target(http_output_binding.port),
                            reason="binding",
                        )
                    )
                for failure in facet.failures:
                    dependencies.append(
                        Dependency(
                            source=facet_ref,
                            target=failure.failure.ref,
                            reason="failure",
                        )
                    )
