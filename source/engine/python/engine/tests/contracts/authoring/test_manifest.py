from __future__ import annotations

from dryv.engine.contracts.authoring import AuthorManifest


def test_author_manifest_keeps_version_families_separate() -> None:
    manifest = AuthorManifest.model_validate(
        {
            "kind": "dryv.author",
            "manifestVersion": 1,
            "id": "dryv.python",
            "version": "2.0.0",
            "language": {"id": "python", "extensions": [".py"]},
            "author": {
                "ecosystem": "pypi",
                "package": "dryv-author",
                "versions": {"supported": ">=2 <3"},
            },
            "compiler": {
                "ecosystem": "pypi",
                "package": "dryv-compiler",
                "version": "2.4.0",
                "executable": "dryv-py",
                "authorCompatibility": ">=2.2 <3",
            },
            "protocol": {"name": "dryv-authoring", "versions": ["1.0"]},
            "runtimeIR": {"emits": ["dryv.ir/v1alpha1"]},
            "execution": {"transport": "stdio", "framing": "jsonl"},
            "projectRuntime": {"required": True, "discovery": "compiler"},
            "capabilities": {
                "streaming": True,
                "batching": True,
                "sourceLocations": True,
            },
        }
    )

    assert manifest.author.versions.supported == ">=2 <3"
    assert manifest.compiler.version == "2.4.0"
    assert manifest.compiler.author_compatibility == ">=2.2 <3"
    assert manifest.protocol.versions == ["1.0"]
    assert manifest.runtime_ir.emits == ["dryv.ir/v1alpha1"]
