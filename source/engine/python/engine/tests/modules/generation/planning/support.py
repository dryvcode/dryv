from __future__ import annotations

from collections.abc import Mapping, Sequence
from json import dumps

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualFile, VirtualWorkspace


def project_from_documents(
    *,
    ir: str,
    manifests: Mapping[str, str],
    resources: Sequence[VirtualFile],
    destinations: Mapping[str, str] | None = None,
    destination_imports: Mapping[str, tuple[str, str]] | None = None,
    pack_destinations: Mapping[str, Sequence[str]] | None = None,
    pack_destination_roots: Mapping[str, Sequence[str]] | None = None,
    bindings: Mapping[str, Mapping[str, str]] | None = None,
    pack_outputs: Mapping[str, Mapping[str, Mapping[str, object]]] | None = None,
    pack_output_slots: Mapping[str, Mapping[str, str]] | None = None,
) -> EngineProject:
    usage: list[str] = [
        "version: dryv/v1alpha1",
        "sources:",
        "  authoring:",
        "    ir: { type: ir, path: dryv.ir.yaml }",
        "  packs:",
    ]
    for pack in sorted(manifests):
        usage.append(f"    {pack}: {{ path: packs/{pack} }}")

    destination_paths = destinations or {"output": "."}
    usage.append("destinations:")
    for key, path in sorted(destination_paths.items()):
        usage.extend((f"  {key}:", f"    path: {path}"))
        imports = (destination_imports or {}).get(key)
        if imports is not None:
            root, prefix = imports
            usage.extend(
                (
                    "    imports:",
                    f"      root: {dumps(root)}",
                    f"      prefix: {dumps(prefix)}",
                )
            )
    usage.extend(("authoring:", "  source: { $ref: '#/sources/authoring/ir' }"))

    usage.append("packs:")
    for pack in sorted(manifests):
        usage.extend(
            (
                f"  {pack}:",
                "    source:",
                f"      $ref: '#/sources/packs/{pack}'",
                "      path: .",
            )
        )
        aliases = tuple(sorted((pack_destinations or {}).get(pack, ())))
        destination = aliases[0] if aliases else next(iter(sorted(destination_paths)))
        roots = tuple((pack_destination_roots or {}).get(pack, ()))
        if roots:
            usage.extend(
                ("    destination:", f"      $ref: '#/destinations/{destination}'", "      root:")
            )
            for segment in roots:
                usage.append(f"        - {segment}")
        else:
            usage.append(f"    destination: {{ $ref: '#/destinations/{destination}' }}")
        slots = sorted((pack_output_slots or {}).get(pack, {}).items())
        if slots:
            usage.append("    destinations:")
            for slot, target in slots:
                usage.append(f"      {slot}: {{ $ref: '#/destinations/{target}' }}")
        bound = sorted((bindings or {}).get(pack, {}).items())
        if bound:
            usage.append("    bind:")
            for slot, provider in bound:
                usage.extend((f"      {slot}:", f"        $ref: '#/packs/{provider}'"))
        outputs = (pack_outputs or {}).get(pack, {})
        if outputs:
            usage.append("    outputs:")
            for template_key, output in sorted(outputs.items()):
                usage.append(f"      {template_key}:")
                for key, value in sorted(output.items()):
                    if isinstance(value, list):
                        usage.append(f"        {key}:")
                        for item in value:
                            usage.append(f"          - {item}")
                    else:
                        usage.append(f"        {key}: {value}")

    files: list[VirtualFile] = [
        TextFile(path="dryv.yaml", content="\n".join((*usage, ""))),
        TextFile(path="dryv.ir.yaml", content=ir),
    ]
    for pack, manifest in sorted(manifests.items()):
        files.append(
            TextFile(
                path=f"packs/{pack}/dryv.pack.yaml",
                content=manifest,
            )
        )
    files.extend(resources)
    return EngineProject(workspace=VirtualWorkspace(files=files))
