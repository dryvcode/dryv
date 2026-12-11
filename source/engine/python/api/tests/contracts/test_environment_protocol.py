from __future__ import annotations

import json
import unittest

from dryv.engine.contracts.engine import PrepareRequest
from dryv.engine.contracts.engine.environment import (
    EnvironmentRequest,
    ResourceReadRequirement,
    ResourceReadResult,
)

from dryv.api.server.protocol import (
    encode_environment_request,
    parse_environment_response_text,
    parse_prepare_request,
)


class EnvironmentProtocolTests(unittest.TestCase):
    def test_prepare_payload_parses_environment_report(self) -> None:
        request = parse_prepare_request(
            {
                "operation": "prepare",
                "request_id": "prepare-1",
                "project": {
                    "entrypoint": "dryv.yaml",
                    "workspace": {
                        "files": [
                            {
                                "kind": "text",
                                "path": "dryv.yaml",
                                "content": "version: dryv/v1alpha1\n",
                            }
                        ]
                    },
                },
                "environment": {
                    "sessionId": "session-1",
                    "buildId": "build-1",
                    "capabilities": {
                        "protocolVersion": "dryv.environment/v1alpha1",
                        "operations": ["resource.read"],
                    },
                },
            }
        )

        self.assertIsInstance(request, PrepareRequest)
        self.assertEqual(request.environment.session_id, "session-1")
        self.assertEqual(request.environment.capabilities.operations, ["resource.read"])

    def test_environment_request_wire_preserves_correlation_and_reason(self) -> None:
        request = EnvironmentRequest(
            session_id="session-1",
            build_id="build-1",
            request_id="environment-1",
            requirement=ResourceReadRequirement(
                requirement_id="author.manifest.read",
                reason="author manifest is required",
                path="dryv.author.yaml",
            ),
        )

        payload = json.loads(encode_environment_request(request))

        self.assertEqual(payload["protocolVersion"], "dryv.environment/v1alpha1")
        self.assertEqual(payload["requestId"], "environment-1")
        self.assertEqual(payload["requirement"]["operation"], "resource.read")
        self.assertEqual(payload["requirement"]["reason"], "author manifest is required")

    def test_binary_environment_response_decodes_only_at_wire_boundary(self) -> None:
        response = parse_environment_response_text(
            json.dumps(
                {
                    "protocolVersion": "dryv.environment/v1alpha1",
                    "sessionId": "session-1",
                    "buildId": "build-1",
                    "requestId": "environment-1",
                    "result": {
                        "operation": "resource.read",
                        "resource": {
                            "kind": "binary",
                            "path": "assets/icon.bin",
                            "encoding": "base64",
                            "content": "AAE=",
                        },
                    },
                }
            )
        )

        self.assertIsInstance(response.result, ResourceReadResult)
        assert isinstance(response.result, ResourceReadResult)
        self.assertEqual(response.result.resource.content, b"\x00\x01")


if __name__ == "__main__":
    unittest.main()
