from __future__ import annotations

import json
import unittest

from dryv.api.contracts.api import ArtifactStarted
from dryv.api.server.protocol import encode_generation_event


class GenerationEventTests(unittest.TestCase):
    def test_artifact_start_declares_binary_kind(self) -> None:
        event = ArtifactStarted(
            request_id="generate-1",
            id="artifact:assets:logo",
            pack="assets",
            artifact="logo",
            path="public/logo.bin",
            action="write",
            role="asset",
            kind="binary",
        )

        encoded = json.loads(encode_generation_event(event))

        self.assertEqual(encoded["type"], "artifact.started")
        self.assertEqual(encoded["id"], "artifact:assets:logo")
        self.assertEqual(encoded["kind"], "binary")
        self.assertEqual(encoded["path"], "public/logo.bin")

    def test_delete_artifact_requires_delete_kind(self) -> None:
        with self.assertRaises(ValueError):
            ArtifactStarted(
                request_id="generate-1",
                id="artifact:assets:old",
                pack="assets",
                artifact="old",
                path="public/old.bin",
                action="delete",
                role="asset",
                kind="binary",
            )


if __name__ == "__main__":
    unittest.main()
