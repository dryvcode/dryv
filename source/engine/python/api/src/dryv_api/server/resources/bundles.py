"""Defensive ZIP decoding boundary for Dryv resource bundles.

Raw JSON mappings and ZIP metadata exist only in this module. Successful decoding
returns immutable typed resource contracts.
"""

from __future__ import annotations

import hashlib
import json
import stat
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from io import BytesIO
from typing import Literal

from dryv_api.contracts.resources import (
    RESOURCE_BUNDLE_MANIFEST_PATH,
    RESOURCE_BUNDLE_VERSION,
    BinaryBundledResourceFile,
    BundledResourceFile,
    DecodedPackResourceBundle,
    GitPackProvenance,
    LocalPackProvenance,
    PackProvenance,
    ResourceBundleFile,
    ResourceBundleManifest,
    TextBundledResourceFile,
)


@dataclass(frozen=True, slots=True)
class ResourceBundleLimits:
    max_archive_bytes: int = 128 * 1024 * 1024
    max_manifest_bytes: int = 2 * 1024 * 1024
    max_entries: int = 10_001
    max_file_bytes: int = 32 * 1024 * 1024
    max_expanded_bytes: int = 256 * 1024 * 1024
    max_compression_ratio: float = 200.0
    compression_ratio_min_bytes: int = 1024 * 1024

    def __post_init__(self) -> None:
        integer_limits = (
            self.max_archive_bytes,
            self.max_manifest_bytes,
            self.max_entries,
            self.max_file_bytes,
            self.max_expanded_bytes,
            self.compression_ratio_min_bytes,
        )
        if any(value <= 0 for value in integer_limits):
            raise ValueError("resource bundle limits must be positive")
        if self.max_compression_ratio <= 1:
            raise ValueError("max_compression_ratio must be greater than 1")


def _object(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    for key in value:
        if not isinstance(key, str):
            raise ValueError(f"{field} keys must be strings")
    return value


def _array(value: object, field: str) -> Sequence[object]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be an array")
    return value


def _string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _optional_string(value: object, field: str) -> str | None:
    if value is None:
        return None
    return _string(value, field)


def _integer(value: object, field: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def _only_fields(
    data: Mapping[str, object],
    *,
    field: str,
    required: set[str],
    optional: set[str] | None = None,
) -> None:
    optional_fields = optional if optional is not None else set()
    keys = set(data)
    missing = required - keys
    if missing:
        raise ValueError(f"{field} is missing required fields: {', '.join(sorted(missing))}")
    unknown = keys - required - optional_fields
    if unknown:
        raise ValueError(f"{field} has unknown fields: {', '.join(sorted(unknown))}")


def _parse_file(value: object, index: int) -> ResourceBundleFile:
    data = _object(value, f"files[{index}]")
    _only_fields(
        data,
        field=f"files[{index}]",
        required={"path", "archivePath", "kind", "sha256", "size"},
    )
    kind = _string(data["kind"], f"files[{index}].kind")
    typed_kind: Literal["text", "binary"]
    if kind == "text":
        typed_kind = "text"
    elif kind == "binary":
        typed_kind = "binary"
    else:
        raise ValueError(f"files[{index}].kind must be 'text' or 'binary'")
    return ResourceBundleFile(
        path=_string(data["path"], f"files[{index}].path"),
        archive_path=_string(data["archivePath"], f"files[{index}].archivePath"),
        kind=typed_kind,
        sha256=_string(data["sha256"], f"files[{index}].sha256"),
        size=_integer(data["size"], f"files[{index}].size"),
    )


def _parse_provenance(value: object) -> PackProvenance:
    data = _object(value, "provenance")
    provider = _string(data.get("provider"), "provenance.provider")
    if provider == "client.local":
        _only_fields(
            data,
            field="provenance",
            required={"provider", "path", "contentDigest"},
        )
        return LocalPackProvenance(
            provider="client.local",
            path=_string(data["path"], "provenance.path"),
            content_digest=_string(data["contentDigest"], "provenance.contentDigest"),
        )
    if provider == "client.git-native":
        _only_fields(
            data,
            field="provenance",
            required={
                "provider",
                "repository",
                "requestedRevision",
                "resolvedRevision",
                "path",
                "contentDigest",
            },
        )
        return GitPackProvenance(
            provider="client.git-native",
            repository=_string(data["repository"], "provenance.repository"),
            requested_revision=_optional_string(
                data["requestedRevision"], "provenance.requestedRevision"
            ),
            resolved_revision=_string(data["resolvedRevision"], "provenance.resolvedRevision"),
            path=_optional_string(data["path"], "provenance.path"),
            content_digest=_string(data["contentDigest"], "provenance.contentDigest"),
        )
    raise ValueError(f"unsupported resource provenance provider: {provider!r}")


def parse_resource_bundle_manifest_text(raw: str) -> ResourceBundleManifest:
    try:
        value: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("resource bundle manifest contains invalid JSON") from exc
    data = _object(value, "resource bundle manifest")
    _only_fields(
        data,
        field="resource bundle manifest",
        required={"version", "kind", "requestId", "pack", "contentDigest", "files", "provenance"},
    )
    version = _string(data["version"], "version")
    if version != RESOURCE_BUNDLE_VERSION:
        raise ValueError(f"unsupported resource bundle version: {version!r}")
    kind = _string(data["kind"], "kind")
    if kind != "pack":
        raise ValueError("resource bundle kind must be 'pack'")
    parsed_files = tuple(
        _parse_file(item, index) for index, item in enumerate(_array(data["files"], "files"))
    )
    files = tuple(sorted(parsed_files, key=lambda item: item.path))
    return ResourceBundleManifest(
        version="dryv.resource-bundle/v1alpha1",
        kind="pack",
        request_id=_string(data["requestId"], "requestId"),
        pack=_string(data["pack"], "pack"),
        content_digest=_string(data["contentDigest"], "contentDigest"),
        files=files,
        provenance=_parse_provenance(data["provenance"]),
    )


def _canonical_archive_path(value: str) -> None:
    if not value or "\0" in value or "\\" in value or value.startswith("/"):
        raise ValueError(f"unsafe ZIP entry path: {value!r}")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"unsafe ZIP entry path: {value!r}")


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    unix_mode = (info.external_attr >> 16) & 0xFFFF
    return unix_mode != 0 and stat.S_ISLNK(unix_mode)


def _validate_zip_info(info: zipfile.ZipInfo, limits: ResourceBundleLimits) -> None:
    _canonical_archive_path(info.filename)
    if info.is_dir():
        raise ValueError(f"resource bundle must not contain directory entries: {info.filename}")
    if info.flag_bits & 0x1:
        raise ValueError(f"resource bundle must not contain encrypted entries: {info.filename}")
    if _is_symlink(info):
        raise ValueError(f"resource bundle must not contain symbolic links: {info.filename}")
    if info.file_size > limits.max_file_bytes and info.filename != RESOURCE_BUNDLE_MANIFEST_PATH:
        raise ValueError(f"resource bundle file exceeds size limit: {info.filename}")
    if (
        info.filename == RESOURCE_BUNDLE_MANIFEST_PATH
        and info.file_size > limits.max_manifest_bytes
    ):
        raise ValueError("resource bundle manifest exceeds size limit")
    if info.file_size >= limits.compression_ratio_min_bytes:
        if info.compress_size <= 0:
            raise ValueError(
                f"resource bundle has suspicious compression metadata: {info.filename}"
            )
        ratio = info.file_size / info.compress_size
        if ratio > limits.max_compression_ratio:
            raise ValueError(f"resource bundle compression ratio exceeds limit: {info.filename}")


def _sha256(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def _resource_digest(files: tuple[ResourceBundleFile, ...]) -> str:
    digest = hashlib.sha256()
    digest.update(b"dryv.resource/v1\0")
    for item in sorted(files, key=lambda value: value.path):
        digest.update(item.path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(item.sha256.encode("utf-8"))
        digest.update(b"\n")
    return f"sha256:{digest.hexdigest()}"


def decode_pack_resource_bundle(
    archive: bytes,
    limits: ResourceBundleLimits | None = None,
) -> DecodedPackResourceBundle:
    resolved_limits = limits or ResourceBundleLimits()
    if len(archive) > resolved_limits.max_archive_bytes:
        raise ValueError("resource bundle archive exceeds size limit")
    try:
        zipped = zipfile.ZipFile(BytesIO(archive), mode="r")
    except (zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
        raise ValueError("resource bundle is not a valid ZIP archive") from exc

    with zipped:
        infos = zipped.infolist()
        if not infos:
            raise ValueError("resource bundle archive is empty")
        if len(infos) > resolved_limits.max_entries:
            raise ValueError("resource bundle exceeds entry-count limit")

        by_name: dict[str, zipfile.ZipInfo] = {}
        expanded_bytes = 0
        for info in infos:
            _validate_zip_info(info, resolved_limits)
            if info.filename in by_name:
                raise ValueError(f"resource bundle contains duplicate ZIP entry: {info.filename}")
            by_name[info.filename] = info
            expanded_bytes += info.file_size
            if expanded_bytes > resolved_limits.max_expanded_bytes:
                raise ValueError("resource bundle exceeds expanded-size limit")

        manifest_info = by_name.get(RESOURCE_BUNDLE_MANIFEST_PATH)
        if manifest_info is None:
            raise ValueError(f"resource bundle does not contain {RESOURCE_BUNDLE_MANIFEST_PATH}")
        manifest_bytes = zipped.read(manifest_info)
        try:
            manifest_text = manifest_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ValueError("resource bundle manifest must be UTF-8 JSON") from exc
        manifest = parse_resource_bundle_manifest_text(manifest_text)

        expected_names = {RESOURCE_BUNDLE_MANIFEST_PATH}
        expected_names.update(item.archive_path for item in manifest.files)
        actual_names = set(by_name)
        missing = expected_names - actual_names
        if missing:
            raise ValueError(f"resource bundle is missing entries: {', '.join(sorted(missing))}")
        extra = actual_names - expected_names
        if extra:
            raise ValueError(
                f"resource bundle contains undeclared entries: {', '.join(sorted(extra))}"
            )

        decoded: list[BundledResourceFile] = []
        for descriptor in manifest.files:
            info = by_name[descriptor.archive_path]
            content = zipped.read(info)
            if len(content) != descriptor.size:
                raise ValueError(f"resource bundle file size mismatch: {descriptor.path}")
            if _sha256(content) != descriptor.sha256:
                raise ValueError(f"resource bundle file digest mismatch: {descriptor.path}")
            if descriptor.kind == "text":
                try:
                    text = content.decode("utf-8", errors="strict")
                except UnicodeDecodeError as exc:
                    raise ValueError(
                        f"resource bundle text file is not valid UTF-8: {descriptor.path}"
                    ) from exc
                decoded.append(
                    TextBundledResourceFile(
                        kind="text",
                        path=descriptor.path,
                        content=text,
                        sha256=descriptor.sha256,
                        size=descriptor.size,
                    )
                )
            else:
                decoded.append(
                    BinaryBundledResourceFile(
                        kind="binary",
                        path=descriptor.path,
                        content=content,
                        sha256=descriptor.sha256,
                        size=descriptor.size,
                    )
                )

        if _resource_digest(manifest.files) != manifest.content_digest:
            raise ValueError("resource bundle contentDigest does not match its files")
        pack_manifest = next((item for item in decoded if item.path == "dryv.pack.yaml"), None)
        if pack_manifest is None:
            raise ValueError("resource bundle pack does not contain dryv.pack.yaml")
        if pack_manifest.kind != "text":
            raise ValueError("resource bundle dryv.pack.yaml must be UTF-8 text")
        return DecodedPackResourceBundle(manifest=manifest, files=tuple(decoded))
