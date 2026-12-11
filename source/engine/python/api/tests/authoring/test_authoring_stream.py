from __future__ import annotations

import asyncio
import unittest
from collections.abc import AsyncIterator

from dryv.api.authoring import AuthoringIngestionCompletion, AuthoringStreamBridge


class RuntimeIngestion:
    def __init__(self) -> None:
        self.frames: list[str] = []
        self.cancelled = False

    async def ingest_frame(self, session_id: str, build_id: str, frame: str) -> None:
        self.frames.append(f"{session_id}:{build_id}:{frame}")

    async def finalize(self, session_id: str, build_id: str) -> AuthoringIngestionCompletion:
        del session_id, build_id
        return AuthoringIngestionCompletion(
            completed=True,
            item_count=2,
            digest="sha256:test",
        )

    async def cancel(self, session_id: str, build_id: str) -> None:
        del session_id, build_id
        self.cancelled = True


async def _frames() -> AsyncIterator[str]:
    yield '{"type":"begin"}'
    yield '{"type":"end"}'


class AuthoringStreamTests(unittest.TestCase):
    def test_stream_bridge_is_sequential_and_requires_completion(self) -> None:
        async def run() -> tuple[AuthoringIngestionCompletion, RuntimeIngestion]:
            runtime = RuntimeIngestion()
            completion = await AuthoringStreamBridge(runtime).ingest(
                session_id="session-1",
                build_id="build-1",
                frames=_frames(),
            )
            return completion, runtime

        completion, runtime = asyncio.run(run())

        self.assertTrue(completion.completed)
        self.assertEqual(len(runtime.frames), 2)
        self.assertFalse(runtime.cancelled)


if __name__ == "__main__":
    unittest.main()
