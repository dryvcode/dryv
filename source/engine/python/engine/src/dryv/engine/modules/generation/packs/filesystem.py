from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal

from pathspec import GitIgnoreSpec

from dryv.engine.contracts.engine import BinaryFile, TextFile, VirtualWorkspace
from dryv.engine.contracts.generation.packs import DryvPack, validate_filename_text

PackResourceMode = Literal["raw", "rendered"]

_CONTROL_FILES = frozenset({"dryv.pack.yaml", "dryv.yaml", "dryv.lock.yaml", ".dryvignore"})
_SOFT_DEFAULT_IGNORES = (
    ".git/",
    "node_modules/",
    ".venv/",
    "venv/",
    "__pycache__/",
    "dist/",
    "build/",
    "out/",
    "target/",
    ".next/",
    ".turbo/",
    "coverage/",
    ".cache/",
    ".env",
)


@dataclass(frozen=True, slots=True)
class PackSourceSafetyPolicy:
    """Engine-owned hard safety limits.

    Task 01 deliberately does not define default numeric thresholds. A caller may
    provide policy values without making those values part of pack semantics.
    """

    max_file_bytes: int | None = None
    max_total_bytes: int | None = None
    max_files: int | None = None

    def __post_init__(self) -> None:
        for name, value in (
            ("max_file_bytes", self.max_file_bytes),
            ("max_total_bytes", self.max_total_bytes),
            ("max_files", self.max_files),
        ):
            if value is not None and value < 1:
                raise ValueError(f"{name} must be positive when configured")


@dataclass(frozen=True, slots=True)
class ResolvedPackProvider:
    """Resolved provider capabilities available to one pack planning boundary."""

    name: str
    extensions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("provider name must not be empty")
        if len(self.extensions) != len(set(self.extensions)):
            raise ValueError("provider extensions must be unique")
        for extension in self.extensions:
            if (
                not extension.startswith(".")
                or len(extension) < 2
                or "/" in extension
                or "\\" in extension
            ):
                raise ValueError("provider extensions must be terminal suffixes")


@dataclass(frozen=True, slots=True)
class DiscoveredPackFile:
    source_path: str
    source_relative_path: str
    static_output_path: str
    template_key: str | None
    mode: PackResourceMode
    renderer: str | None
    renderer_extension: str | None
    binary: bool
    ownership: Literal["managed", "scaffold"] = "managed"


@dataclass(frozen=True, slots=True)
class IgnoredPackResource:
    source_relative_path: str
    reason: str


@dataclass(frozen=True, slots=True)
class PackDiscoveryResult:
    files: tuple[DiscoveredPackFile, ...]
    ignored: tuple[IgnoredPackResource, ...]


class PackDiscoveryError(RuntimeError):
    def __init__(self, code: str, message: str, *, path: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.path = path


def _join(root: str, relative: str) -> str:
    root_path = PurePosixPath(root)
    if relative == ".":
        return str(root_path)
    return str(root_path / relative)


def _is_under(path: str, root: str) -> bool:
    path_parts = PurePosixPath(path).parts
    root_parts = PurePosixPath(root).parts
    return len(path_parts) >= len(root_parts) and path_parts[: len(root_parts)] == root_parts


def _relative_to(path: str, root: str) -> str:
    path_parts = PurePosixPath(path).parts
    root_parts = PurePosixPath(root).parts
    return str(PurePosixPath(*path_parts[len(root_parts) :]))


def _read_ignore(workspace: VirtualWorkspace, pack_root: str) -> tuple[str, ...]:
    ignore_path = _join(pack_root, ".dryvignore")
    for resource in workspace.files:
        if resource.path != ignore_path:
            continue
        if not isinstance(resource, TextFile):
            raise PackDiscoveryError(
                "pack.ignore.not_text",
                f"{ignore_path!r} must be a text file",
                path=ignore_path,
            )
        return tuple(resource.content.splitlines())
    return ()


def _ignore_spec(workspace: VirtualWorkspace, pack_root: str) -> GitIgnoreSpec:
    lines = (*_SOFT_DEFAULT_IGNORES, *_read_ignore(workspace, pack_root))
    return GitIgnoreSpec.from_lines(lines)


def _renderer_extensions(
    pack: DryvPack,
    providers: Mapping[str, ResolvedPackProvider],
) -> dict[str, str]:
    result: dict[str, str] = {}
    for requirement in pack.plugins:
        provider = providers.get(requirement.name)
        if requirement.extensions is not None:
            active_extensions = tuple(requirement.extensions)
            if provider is not None:
                unsupported = sorted(set(active_extensions) - set(provider.extensions))
                if unsupported:
                    raise PackDiscoveryError(
                        "pack.requirement.extension_unsupported",
                        (
                            f"provider {requirement.name!r} does not advertise required "
                            f"extensions: {', '.join(unsupported)}"
                        ),
                    )
        elif provider is not None:
            active_extensions = provider.extensions
        else:
            active_extensions = ()

        for extension in active_extensions:
            previous = result.get(extension)
            if previous is not None and previous != requirement.name:
                raise PackDiscoveryError(
                    "pack.requirement.extension_conflict",
                    (
                        f"renderer extension {extension!r} is provided by both "
                        f"{previous!r} and {requirement.name!r}"
                    ),
                )
            result[extension] = requirement.name
    return result


def _renderer_for(filename: str, extensions: dict[str, str]) -> tuple[str, str] | None:
    for extension in sorted(extensions, key=len, reverse=True):
        if filename.endswith(extension):
            return extensions[extension], extension
    return None


def _resource_size(resource: TextFile | BinaryFile) -> int:
    if isinstance(resource, TextFile):
        return len(resource.content.encode("utf-8"))
    return len(resource.content)


def _validate_policy(
    resources: list[TextFile | BinaryFile],
    policy: PackSourceSafetyPolicy,
) -> None:
    if policy.max_files is not None and len(resources) > policy.max_files:
        raise PackDiscoveryError(
            "pack.source.too_many_files",
            f"pack source contains {len(resources)} files; policy allows {policy.max_files}",
        )
    total = 0
    for resource in resources:
        size = _resource_size(resource)
        if policy.max_file_bytes is not None and size > policy.max_file_bytes:
            raise PackDiscoveryError(
                "pack.source.file_too_large",
                f"pack source file {resource.path!r} exceeds the configured safety limit",
            )
        total += size
    if policy.max_total_bytes is not None and total > policy.max_total_bytes:
        raise PackDiscoveryError(
            "pack.source.too_large",
            "pack source exceeds the configured aggregate safety limit",
        )


def _classify_relative_path(
    pack: DryvPack,
    relative_path: str,
    *,
    source_path: str,
) -> tuple[str | None, str]:
    parts = list(PurePosixPath(relative_path).parts)
    marker_indexes: list[int] = []
    template_key: str | None = None

    for index, part in enumerate(parts[:-1]):
        has_brace = "{" in part or "}" in part
        is_marker = part.startswith("{") and part.endswith("}") and len(part) > 2
        if has_brace and not is_marker:
            raise PackDiscoveryError(
                "pack.source.marker_invalid",
                f"malformed template marker directory {part!r} in {relative_path!r}",
                path=source_path,
            )
        if not is_marker:
            if "$(" in part or "$" in part:
                raise PackDiscoveryError(
                    "pack.source.dynamic_directory",
                    f"dynamic directory {part!r} is not allowed; use output.path",
                    path=source_path,
                )
            continue
        marker_indexes.append(index)
        key = part[1:-1]
        if key not in pack.templates:
            raise PackDiscoveryError(
                "pack.source.template_marker_unknown",
                f"template marker {part!r} references missing template {key!r}",
                path=source_path,
            )
        template_key = key

    if len(marker_indexes) > 1:
        raise PackDiscoveryError(
            "pack.source.nested_template_marker",
            f"resource {relative_path!r} is nested under more than one template marker",
            path=source_path,
        )

    filename = parts[-1]
    output_name = filename
    if template_key is not None:
        template = pack.templates[template_key]
        allow_name = template.output is not None and template.output.name is not None
        try:
            validate_filename_text(filename, allow_name=allow_name)
        except ValueError as exc:
            raise PackDiscoveryError(
                "pack.source.filename_invalid",
                f"invalid template filename {filename!r}: {exc}",
                path=source_path,
            ) from exc
    elif "$" in filename:
        try:
            validate_filename_text(filename, allow_name=False)
        except ValueError as exc:
            raise PackDiscoveryError(
                "pack.source.filename_invalid",
                f"invalid global filename {filename!r}: {exc}",
                path=source_path,
            ) from exc

    if marker_indexes:
        del parts[marker_indexes[0]]
    if not parts:
        raise PackDiscoveryError(
            "pack.source.invalid_resource_path",
            f"resource {relative_path!r} has no output path after marker removal",
            path=source_path,
        )
    output_name = str(PurePosixPath(*parts))
    return template_key, output_name


def discover_pack_files(
    workspace: VirtualWorkspace,
    *,
    pack_root: str,
    pack: DryvPack,
    policy: PackSourceSafetyPolicy | None = None,
    providers: Mapping[str, ResolvedPackProvider] | None = None,
) -> PackDiscoveryResult:
    """Discover safe typed pack resources from the Engine virtual workspace."""

    source_root = _join(pack_root, pack.source)
    if pack.source == ".":
        source_root = str(PurePosixPath(pack_root))

    ignore = _ignore_spec(workspace, pack_root)
    extensions = _renderer_extensions(pack, providers or {})
    candidates: list[TextFile | BinaryFile] = []
    ignored: list[IgnoredPackResource] = []
    source_seen = False

    for resource in sorted(workspace.files, key=lambda item: item.path):
        if not _is_under(resource.path, source_root):
            continue
        source_seen = True
        relative = _relative_to(resource.path, source_root)
        if relative in {"", "."}:
            continue
        if any(part in _CONTROL_FILES for part in PurePosixPath(relative).parts):
            ignored.append(IgnoredPackResource(relative, "Dryv control file"))
            continue
        if ignore.match_file(relative):
            ignored.append(IgnoredPackResource(relative, "matched .dryvignore/default ignore"))
            continue
        candidates.append(resource)

    if not source_seen:
        raise PackDiscoveryError(
            "pack.source.missing",
            f"pack source root {source_root!r} does not exist in the virtual workspace",
            path=_join(pack_root, "dryv.pack.yaml"),
        )

    _validate_policy(candidates, policy or PackSourceSafetyPolicy())

    marker_locations: dict[str, str] = {}
    discovered: list[DiscoveredPackFile] = []
    for resource in candidates:
        relative = _relative_to(resource.path, source_root)
        template_key, static_path = _classify_relative_path(
            pack,
            relative,
            source_path=resource.path,
        )
        if template_key is not None:
            parts = PurePosixPath(relative).parts
            marker_part = f"{{{template_key}}}"
            marker_index = parts.index(marker_part)
            marker_location = str(PurePosixPath(*parts[: marker_index + 1]))
            previous = marker_locations.get(template_key)
            if previous is None:
                marker_locations[template_key] = marker_location
            elif previous != marker_location:
                raise PackDiscoveryError(
                    "pack.source.template_marker_duplicate",
                    f"template {template_key!r} has multiple filesystem marker boundaries",
                    path=resource.path,
                )

        filename = PurePosixPath(relative).name
        renderer_match = _renderer_for(filename, extensions)
        if renderer_match is None:
            mode: PackResourceMode = "raw"
            renderer = None
            renderer_extension = None
        else:
            renderer, renderer_extension = renderer_match
            mode = "rendered"
            if isinstance(resource, BinaryFile):
                raise PackDiscoveryError(
                    "pack.source.rendered_binary",
                    f"rendered template {relative!r} must be a text file",
                    path=resource.path,
                )
            static_path = static_path[: -len(renderer_extension)]
            if not PurePosixPath(static_path).name:
                raise PackDiscoveryError(
                    "pack.source.renderer_suffix_only",
                    f"rendered template {relative!r} has no filename before renderer suffix",
                    path=resource.path,
                )

        ownership: Literal["managed", "scaffold"] = "managed"
        resource_name = PurePosixPath(static_path).name
        if resource_name.endswith(".sf"):
            ownership = "scaffold"
            static_path = str(PurePosixPath(static_path).with_name(resource_name[:-3]))
        discovered.append(
            DiscoveredPackFile(
                source_path=resource.path,
                source_relative_path=relative,
                static_output_path=static_path,
                template_key=template_key,
                mode=mode,
                renderer=renderer,
                renderer_extension=renderer_extension,
                binary=isinstance(resource, BinaryFile),
                ownership=ownership,
            )
        )

    for template_key, template in pack.templates.items():
        if (
            template_key not in marker_locations
            and template.__class__.__name__ != "GlobalTemplateDefinition"
        ):
            raise PackDiscoveryError(
                "pack.source.template_marker_missing",
                f"template {template_key!r} has no {{template-key}} filesystem boundary",
                path=_join(pack_root, "dryv.pack.yaml"),
            )

    return PackDiscoveryResult(
        files=tuple(discovered),
        ignored=tuple(sorted(ignored, key=lambda item: item.source_relative_path)),
    )
