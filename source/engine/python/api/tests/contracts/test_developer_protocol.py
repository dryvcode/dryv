from __future__ import annotations

import json
import unittest

from dryv.engine.contracts.engine import (
    AuthorDeveloperResult,
    BinaryFile,
    PackDeveloperPlugin,
    PackDeveloperRequest,
    PackDeveloperResult,
)

from dryv.api.server.protocol import (
    encode_author_developer_result,
    encode_pack_developer_result,
    parse_pack_developer_request,
)


class DeveloperProtocolTests(unittest.TestCase):
    def test_pack_request_decodes_binary_resources(self) -> None:
        request = parse_pack_developer_request(
            {
                "request_id": "pack-1",
                "pack_root": "pack",
                "scenario": "complete",
                "workspace": {
                    "files": [
                        {
                            "kind": "text",
                            "path": "pack/dryv.pack.yaml",
                            "content": "version: dryv.pack/v1alpha1\n",
                        },
                        {
                            "kind": "binary",
                            "path": "pack/templates/logo.bin",
                            "content": "AAEC",
                            "encoding": "base64",
                        },
                    ]
                },
            }
        )

        self.assertIsInstance(request, PackDeveloperRequest)
        binary = request.workspace.files[1]
        self.assertIsInstance(binary, BinaryFile)
        assert isinstance(binary, BinaryFile)
        self.assertEqual(binary.content, b"\x00\x01\x02")

    def test_pack_result_encodes_typed_developer_facts(self) -> None:
        result = PackDeveloperResult(
            request_id="pack-1",
            valid=True,
            pack_key="example",
            scenario="complete",
            source="templates",
            file_count=2,
            planned_artifact_count=3,
            plugins=[
                PackDeveloperPlugin(
                    name="jinja",
                    version="0.1.0",
                    extensions=[".j2"],
                )
            ],
            executables=["ruff"],
        )

        payload = json.loads(encode_pack_developer_result(result))

        self.assertEqual(payload["pack_key"], "example")
        self.assertEqual(payload["plugins"][0]["name"], "jinja")
        self.assertEqual(payload["plugins"][0]["extensions"], [".j2"])
        self.assertEqual(payload["executables"], ["ruff"])

    def test_author_result_encodes_manifest_execution_facts(self) -> None:
        result = AuthorDeveloperResult(
            request_id="author-1",
            valid=True,
            author_id="dryv.python",
            language="python",
            language_extensions=[".py"],
            author_ecosystem="pypi",
            author_package="dryv-author",
            author_version_range=">=0.1.0,<0.2",
            compiler_ecosystem="pypi",
            compiler_package="dryv-compiler",
            compiler_version="0.0.1",
            compiler_executable="dryv-py",
            compiler_author_compatibility=">=0.1.0,<0.2",
            authoring_protocol_versions=["dryv.authoring/v1alpha1"],
            runtime_ir_versions=["dryv.ir/v1alpha1"],
        )

        payload = json.loads(encode_author_developer_result(result))

        self.assertEqual(payload["author_id"], "dryv.python")
        self.assertEqual(payload["compiler_executable"], "dryv-py")
        self.assertEqual(
            payload["authoring_protocol_versions"],
            ["dryv.authoring/v1alpha1"],
        )


if __name__ == "__main__":
    unittest.main()
