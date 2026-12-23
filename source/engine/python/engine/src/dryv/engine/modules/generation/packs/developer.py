from __future__ import annotations

from pathlib import PurePosixPath

import yaml

from dryv.engine.contracts.engine import (
    BinaryFile,
    Diagnostic,
    EngineProject,
    PackDeveloperIgnoredResource,
    PackDeveloperPlugin,
    PackDeveloperRequest,
    PackDeveloperResource,
    PackDeveloperResult,
    PackDeveloperSelection,
    PackDeveloperSubject,
    SourceLocation,
    TextFile,
    VirtualWorkspace,
)
from dryv.engine.contracts.generation.packs import DryvPack, SelectionTemplateDefinition
from dryv.engine.contracts.generation.packs.slots import SLOT_SUBJECTS, SlotName
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.context.registry import METADATA_ROOTS, SUBJECT_CONTEXTS
from dryv.engine.modules.generation.planning import plan_project
from dryv.engine.modules.generation.planning.resolution.inputs import declared_output_slots
from dryv.engine.modules.generation.planning.selection import (
    build_semantic_indexes,
    failed_predicate,
)
from dryv.engine.modules.generation.templates.paths import metadata_root_available
from dryv.engine.modules.semantic.loading import LoaderError, load_workspace_document
from dryv.engine.resources.canonical_ir import load_canonical_ir_scenario

from .filesystem import PackDiscoveryError, PackDiscoveryResult, discover_pack_files

_SYNTHETIC_ROOT = "__dryv_developer"
_PACK_MANIFEST = "dryv.pack.yaml"


def _diagnostic(
    code: str,
    message: str,
    *,
    source: str = "pack",
    path: str | None = None,
) -> Diagnostic:
    return Diagnostic(
        severity="error",
        code=code,
        message=message,
        source=source,
        location=SourceLocation(path=path) if path is not None else None,
    )


def _manifest_path(pack_root: str) -> str:
    return str(PurePosixPath(pack_root) / _PACK_MANIFEST)


def _synthetic_input_value(input_type: str) -> object:
    if input_type == "string":
        return "dryv"
    if input_type == "number":
        return 1
    if input_type == "boolean":
        return True
    return []


def _pack_executables(pack: DryvPack) -> list[str]:
    commands = [
        command.run[0]
        for stage in (pack.actions.files, pack.actions.final)
        for definition in stage.values()
        for command in definition.commands
        if not isinstance(command, str) and command.run and "$(" not in command.run[0]
    ]
    return sorted(set(commands))


def _pack_inputs(pack: DryvPack) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, declaration in pack.inputs.items():
        if declaration.default is not None:
            result[name] = declaration.default
        elif declaration.required:
            result[name] = _synthetic_input_value(declaration.type)
    return result


def _resource_byte_length(resource: TextFile | BinaryFile) -> int:
    if isinstance(resource, TextFile):
        return len(resource.content.encode("utf-8"))
    return len(resource.content)


def _developer_resources(
    request: PackDeveloperRequest,
    discovery: PackDiscoveryResult,
) -> tuple[list[PackDeveloperResource], list[PackDeveloperIgnoredResource], int]:
    discovered = discovery.files
    ignored = discovery.ignored
    workspace = {resource.path: resource for resource in request.workspace.files}
    resources: list[PackDeveloperResource] = []
    source_bytes = 0
    for item in discovered:
        resource = workspace[item.source_path]
        byte_length = _resource_byte_length(resource)
        source_bytes += byte_length
        resources.append(
            PackDeveloperResource(
                path=item.source_relative_path,
                output_path=item.static_output_path,
                template=item.template_key,
                mode=item.mode,
                renderer=item.renderer,
                renderer_extension=item.renderer_extension,
                kind="binary" if item.binary else "text",
                ownership=item.ownership,
                byte_length=byte_length,
            )
        )
    ignored_resources = [
        PackDeveloperIgnoredResource(
            path=item.source_relative_path,
            reason=item.reason,
        )
        for item in ignored
    ]
    return resources, ignored_resources, source_bytes


def _provider_key(slot: SlotName) -> str:
    return slot.replace(".", "-")


def _provider_template_keys(slot: SlotName) -> list[tuple[str, str]]:
    """One providing template per subject the slot covers: (template key, subject)."""
    return [(f"provided-{subject.replace('.', '-')}", subject) for subject in SLOT_SUBJECTS[slot]]


def _provider_manifest(slot: SlotName) -> str:
    key = _provider_key(slot)
    templates = _provider_template_keys(slot)
    document = {
        "version": "dryv.pack/v1alpha1",
        "key": f"dryv.developer.{key}",
        "source": "templates",
        "info": {
            "title": f"Dryv developer provider for {slot}",
            "version": "0.0.0",
            "purpose": "tooling",
        },
        "selections": {
            template: {"subject": subject, "scope": "each"} for template, subject in templates
        },
        "templates": {
            template: {
                "$ref": f"#/selections/{template}",
                "output": {
                    "name": "$(subject.name.kebab)",
                    "symbol": "$(subject.name.pascal)",
                },
            }
            for template, _ in templates
        },
        "provides": {slot: [{"$ref": f"#/templates/{template}"} for template, _ in templates]},
    }
    return yaml.safe_dump(document, sort_keys=False)


def _synthetic_project(
    request: PackDeveloperRequest,
    pack: DryvPack,
) -> EngineProject:
    scenario = load_canonical_ir_scenario(request.scenario)
    files = list(request.workspace.files)

    canonical_path = f"{_SYNTHETIC_ROOT}/dryv.ir.yaml"
    usage_path = f"{_SYNTHETIC_ROOT}/dryv.yaml"
    files.append(TextFile(path=canonical_path, content=scenario.content))

    packs: dict[str, object] = {}
    destinations: dict[str, object] = {"pack": {"path": f"{_SYNTHETIC_ROOT}/output/pack"}}
    pack_sources: dict[str, object] = {"candidate": {"path": request.pack_root}}
    sources: dict[str, object] = {
        "authoring": {"main": {"type": "ir", "path": canonical_path}},
        "packs": pack_sources,
    }

    bindings: dict[str, object] = {}
    for slot in sorted(pack.needs):
        slot_name = slot
        provider = _provider_key(slot_name)
        provider_root = f"{_SYNTHETIC_ROOT}/providers/{provider}"
        files.extend(
            [
                TextFile(
                    path=f"{provider_root}/dryv.pack.yaml",
                    content=_provider_manifest(slot_name),
                ),
            ]
        )
        files.extend(
            TextFile(
                path=f"{provider_root}/templates/{{{template}}}/$(name).txt",
                content=f"Dryv developer provider for {slot_name}.\n",
            )
            for template, _ in _provider_template_keys(slot_name)
        )
        destinations[provider] = {"path": f"{_SYNTHETIC_ROOT}/output/providers/{provider}"}
        pack_sources[provider] = {"path": provider_root}
        packs[provider] = {
            "source": {"$ref": f"#/sources/packs/{provider}", "path": "."},
            "destination": {"$ref": f"#/destinations/{provider}"},
        }
        bindings[slot_name] = {"$ref": f"#/packs/{provider}"}

    # Only the virtual validation fixture supplies these roots. Keep them separate
    # from the default and provider destinations even when their names coincide.
    output_slots: dict[str, dict[str, str]] = {}
    for output_slot in sorted(declared_output_slots(pack)):
        destination = f"slot-{output_slot}"
        destinations[destination] = {"path": f"{_SYNTHETIC_ROOT}/output/slots/{output_slot}"}
        output_slots[output_slot] = {"$ref": f"#/destinations/{destination}"}

    packs["candidate"] = {
        "source": {"$ref": "#/sources/packs/candidate", "path": "."},
        "destination": {"$ref": "#/destinations/pack"},
        "destinations": output_slots,
        "inputs": _pack_inputs(pack),
        "bind": bindings,
    }

    usage = DryvUsage.model_validate(
        {
            "version": "dryv/v1alpha1",
            "sources": sources,
            "destinations": {"ir": {}, **destinations},
            "authoring": {"source": {"$ref": "#/sources/authoring/main"}},
            "packs": packs,
            "applications": {
                "example": {
                    "authoring": {"$ref": "#/sources/authoring/main"},
                    "application": {"$ref": f"#/applications/{scenario.application}"},
                    "packs": [{"$ref": f"#/packs/{name}"} for name in packs],
                }
            },
        }
    )
    files.append(
        TextFile(
            path=usage_path,
            content=yaml.safe_dump(
                usage.model_dump(mode="json", by_alias=True, exclude_none=True),
                sort_keys=False,
            ),
        )
    )
    return EngineProject(
        entrypoint=usage_path,
        workspace=VirtualWorkspace(files=files),
    )


def _explain_selections(pack: DryvPack, project: EngineProject) -> list[PackDeveloperSelection]:
    ir = load_workspace_document(project.workspace, f"{_SYNTHETIC_ROOT}/dryv.ir.yaml")
    assert isinstance(ir, DryvIR)
    indexes = build_semantic_indexes(ir)
    notes: list[PackDeveloperSelection] = []
    for key, selection in sorted(pack.selections.items()):
        context = next(item for item in SUBJECT_CONTEXTS if item.subject == selection.subject)
        root = context.singular_root if selection.scope == "each" else context.plural_root
        subjects: list[PackDeveloperSubject] = []
        for candidate in indexes.selection.for_subject(selection.subject):
            failed = failed_predicate(candidate, selection)
            subjects.append(
                PackDeveloperSubject(
                    ref=candidate.identity.stable_id,
                    matched=failed is None,
                    failed_predicate=failed,
                )
            )
        notes.append(
            PackDeveloperSelection(
                key=key,
                subject=selection.subject,
                scope=selection.scope,
                templates=sorted(
                    name
                    for name, template in pack.templates.items()
                    if isinstance(template, SelectionTemplateDefinition)
                    and template.selection.key == key
                ),
                context_roots=sorted(
                    [root.dotted]
                    + [
                        metadata.root.dotted
                        for metadata in METADATA_ROOTS
                        if metadata_root_available(metadata, selection.scope)
                    ]
                ),
                subjects=subjects,
            )
        )
    return notes


def prepare_pack_developer_project(
    request: PackDeveloperRequest,
) -> tuple[PackDeveloperResult, EngineProject | None]:
    manifest_path = _manifest_path(request.pack_root)
    try:
        loaded = load_workspace_document(request.workspace, manifest_path)
    except LoaderError as exc:
        return (
            PackDeveloperResult(
                request_id=request.request_id,
                valid=False,
                scenario=request.scenario,
                diagnostics=[_diagnostic("pack.manifest.invalid", str(exc), path=manifest_path)],
            ),
            None,
        )

    if not isinstance(loaded, DryvPack):
        return (
            PackDeveloperResult(
                request_id=request.request_id,
                valid=False,
                scenario=request.scenario,
                diagnostics=[
                    _diagnostic(
                        "pack.manifest.wrong_document",
                        f"{manifest_path!r} must contain a dryv.pack document",
                        path=manifest_path,
                    )
                ],
            ),
            None,
        )

    try:
        discovery = discover_pack_files(
            request.workspace,
            pack_root=request.pack_root,
            pack=loaded,
        )
    except PackDiscoveryError as exc:
        return (
            PackDeveloperResult(
                request_id=request.request_id,
                valid=False,
                pack_key=loaded.key,
                scenario=request.scenario,
                source=loaded.source,
                plugins=[
                    PackDeveloperPlugin(
                        name=plugin.name,
                        version=plugin.version,
                        extensions=list(plugin.extensions or []),
                    )
                    for plugin in loaded.plugins
                ],
                executables=_pack_executables(loaded),
                diagnostics=[_diagnostic(exc.code, str(exc), path=exc.path)],
            ),
            None,
        )

    resources, ignored_resources, source_byte_count = _developer_resources(
        request,
        discovery,
    )

    try:
        project = _synthetic_project(request, loaded)
    except (LoaderError, ValueError, RuntimeError) as exc:
        return (
            PackDeveloperResult(
                request_id=request.request_id,
                valid=False,
                pack_key=loaded.key,
                scenario=request.scenario,
                source=loaded.source,
                file_count=len(discovery.files),
                raw_file_count=sum(item.mode == "raw" for item in discovery.files),
                rendered_file_count=sum(item.mode == "rendered" for item in discovery.files),
                ignored_file_count=len(discovery.ignored),
                source_byte_count=source_byte_count,
                resources=resources,
                ignored_resources=ignored_resources,
                plugins=[
                    PackDeveloperPlugin(
                        name=plugin.name,
                        version=plugin.version,
                        extensions=list(plugin.extensions or []),
                    )
                    for plugin in loaded.plugins
                ],
                executables=_pack_executables(loaded),
                diagnostics=[_diagnostic("pack.developer.harness_invalid", str(exc))],
            ),
            None,
        )

    plan = plan_project(project)
    selections = _explain_selections(loaded, project)
    diagnostics = list(plan.diagnostics)
    valid = plan.success
    return (
        PackDeveloperResult(
            request_id=request.request_id,
            valid=valid,
            pack_key=loaded.key,
            scenario=request.scenario,
            source=loaded.source,
            file_count=len(discovery.files),
            raw_file_count=sum(item.mode == "raw" for item in discovery.files),
            rendered_file_count=sum(item.mode == "rendered" for item in discovery.files),
            ignored_file_count=len(discovery.ignored),
            planned_artifact_count=len(plan.artifacts),
            source_byte_count=source_byte_count,
            resources=resources,
            ignored_resources=ignored_resources,
            plugins=[
                PackDeveloperPlugin(
                    name=plugin.name,
                    version=plugin.version,
                    extensions=list(plugin.extensions or []),
                )
                for plugin in loaded.plugins
            ],
            executables=_pack_executables(loaded),
            selections=selections,
            diagnostics=diagnostics,
        ),
        project if valid else None,
    )


def validate_pack_developer(request: PackDeveloperRequest) -> PackDeveloperResult:
    result, _ = prepare_pack_developer_project(request)
    return result
