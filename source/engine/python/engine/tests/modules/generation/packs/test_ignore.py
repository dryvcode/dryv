from __future__ import annotations

from dryv.engine.contracts.engine import TextFile, VirtualWorkspace
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.modules.generation.packs import discover_pack_files


def _pack() -> DryvPack:
    return DryvPack.model_validate(
        {
            "version": "dryv.pack/v1alpha1",
            "key": "example",
            "source": ".",
            "info": {"title": "Example", "version": "1"},
            "templates": {},
        }
    )


def test_dryvignore_uses_gitignore_negation_and_soft_defaults() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(path="packs/example/dryv.pack.yaml", content="manifest"),
            TextFile(
                path="packs/example/.dryvignore",
                content="*.tmp\n!important.tmp\n!dist/keep.txt\n",
            ),
            TextFile(path="packs/example/cache.tmp", content="ignore"),
            TextFile(path="packs/example/important.tmp", content="keep"),
            TextFile(path="packs/example/dist/drop.txt", content="drop"),
            TextFile(path="packs/example/dist/keep.txt", content="keep"),
            TextFile(path="packs/example/.env", content="secret"),
            TextFile(path="packs/example/.env.example", content="example"),
        ]
    )

    result = discover_pack_files(workspace, pack_root="packs/example", pack=_pack())
    paths = {item.source_relative_path for item in result.files}

    assert "important.tmp" in paths
    assert ".env.example" in paths
    assert "cache.tmp" not in paths
    assert "dist/keep.txt" in paths
    assert "dist/drop.txt" not in paths
    assert ".env" not in paths
    assert "dryv.pack.yaml" not in paths
    assert ".dryvignore" not in paths


def test_control_files_cannot_be_unignored() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(path="packs/example/.dryvignore", content="!dryv.yaml\n!dryv.pack.yaml\n"),
            TextFile(path="packs/example/dryv.yaml", content="version: dryv/v1alpha1"),
            TextFile(path="packs/example/dryv.pack.yaml", content="manifest"),
            TextFile(path="packs/example/README.md", content="safe"),
        ]
    )

    result = discover_pack_files(workspace, pack_root="packs/example", pack=_pack())
    paths = {item.source_relative_path for item in result.files}
    assert paths == {"README.md"}
