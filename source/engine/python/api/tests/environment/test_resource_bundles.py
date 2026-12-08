from __future__ import annotations

import hashlib
import io
import json
import stat
import zipfile

import pytest

from dryv.api.server.resources import decode_pack_resource_bundle


def _sha256(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def _resource_digest(files: list[tuple[str, bytes, str]]) -> str:
    digest = hashlib.sha256()
    digest.update(b"dryv.resource/v1\0")
    for path, content, _kind in sorted(files):
        digest.update(path.encode())
        digest.update(b"\0")
        digest.update(_sha256(content).encode())
        digest.update(b"\n")
    return f"sha256:{digest.hexdigest()}"


def _bundle(
    *,
    extra_entries: list[tuple[str, bytes]] | None = None,
    bad_digest: bool = False,
) -> bytes:
    files = [
        ("dryv.pack.yaml", b"version: dryv.pack/v1alpha1\nkey: demo\n", "text"),
        ("templates/item.hbs", b"{{name}}\n", "text"),
        ("assets/data.bin", b"\x00\x01\x02", "binary"),
    ]
    digest = _resource_digest(files)
    manifest = {
        "version": "dryv.resource-bundle/v1alpha1",
        "kind": "pack",
        "requestId": "req-1",
        "pack": "demo",
        "contentDigest": "sha256:" + "0" * 64 if bad_digest else digest,
        "files": [
            {
                "path": path,
                "archivePath": f"files/{path}",
                "kind": kind,
                "sha256": _sha256(content),
                "size": len(content),
            }
            for path, content, kind in files
        ],
        "provenance": {
            "provider": "client.local",
            "path": "packs/demo",
            "contentDigest": "sha256:" + "0" * 64 if bad_digest else digest,
        },
    }
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("dryv.bundle.json", json.dumps(manifest, separators=(",", ":")))
        for path, content, _kind in files:
            archive.writestr(f"files/{path}", content)
        for name, content in extra_entries or []:
            archive.writestr(name, content)
    return stream.getvalue()


def test_decodes_verified_pack_bundle() -> None:
    bundle = decode_pack_resource_bundle(_bundle())
    assert bundle.manifest.request_id == "req-1"
    assert bundle.manifest.pack == "demo"
    assert [item.path for item in bundle.files] == [
        "assets/data.bin",
        "dryv.pack.yaml",
        "templates/item.hbs",
    ]
    assert bundle.files[0].kind == "binary"
    assert bundle.files[1].kind == "text"


def test_rejects_content_digest_mismatch() -> None:
    with pytest.raises(ValueError, match="contentDigest does not match"):
        decode_pack_resource_bundle(_bundle(bad_digest=True))


def test_rejects_undeclared_archive_entry() -> None:
    with pytest.raises(ValueError, match="undeclared entries"):
        decode_pack_resource_bundle(_bundle(extra_entries=[("files/secret.txt", b"secret")]))


def test_rejects_zip_path_traversal() -> None:
    with pytest.raises(ValueError, match="unsafe ZIP entry path"):
        decode_pack_resource_bundle(_bundle(extra_entries=[("../outside", b"x")]))


def test_rejects_zip_symlink_entry() -> None:
    data = _bundle()
    source = zipfile.ZipFile(io.BytesIO(data), "r")
    stream = io.BytesIO()
    with source, zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            target.writestr(info.filename, source.read(info))
        link = zipfile.ZipInfo("files/link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        target.writestr(link, b"target")
    with pytest.raises(ValueError, match="symbolic links"):
        decode_pack_resource_bundle(stream.getvalue())
