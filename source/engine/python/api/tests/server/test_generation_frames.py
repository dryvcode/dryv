from __future__ import annotations

import json

from dryv.api.server.transport.websocket import _MAX_FRAME_CHARACTERS, _frames


def test_small_events_are_sent_unchanged() -> None:
    assert _frames('{"type":"generation.started"}', "r1") == ['{"type":"generation.started"}']


def test_large_events_are_split_into_ordered_parts_that_rejoin() -> None:
    encoded = json.dumps(
        {"type": "generation.completed", "data": "é" * (2 * _MAX_FRAME_CHARACTERS)}
    )

    frames = [json.loads(frame) for frame in _frames(encoded, "r1")]

    assert [frame["index"] for frame in frames] == list(range(len(frames)))
    assert {frame["type"] for frame in frames} == {"message.part"}
    assert {frame["total"] for frame in frames} == {len(frames)}
    assert {frame["request_id"] for frame in frames} == {"r1"}
    assert "".join(frame["data"] for frame in frames) == encoded
