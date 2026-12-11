"""Serve the template protocol over standard input and output.

The same analysis and render capability as the HTTP server, for a client that started this process itself. There
is no port, no discovery race and no HTTP framing. Messages are length-prefixed so a body can be any size:

    REQ <id> <op> <byte count>\\n<body>\\n      (client to server; op is info, analysis or render)
    RES <id> <ok|err> <byte count>\\n<body>\\n  (server to client; an err body is the message)

The body of an analysis or render request is the same JSON the HTTP endpoints take, and the body of the answer is
the JSON they return. Requests are answered in the order they arrive. Only protocol messages go to standard output.
"""

from __future__ import annotations

import json
from typing import BinaryIO

from dryv.api.contracts.plugins.templates import TEMPLATE_PROTOCOL_VERSION
from dryv.api.plugins.templates.parsers import parse_json_object
from dryv.engine.contracts.generation.templates import (
    TemplateAnalysisRequest,
    TemplateRenderRequest,
    TemplateRenderResult,
)

from dryv.templating.jinja import __version__
from dryv.templating.jinja.rendering.analysis import analyze_snapshot, compiled_template
from dryv.templating.jinja.rendering.context import JsonObjectView
from dryv.templating.jinja.rendering.errors import RENDER_ERRORS, describe_render_error
from dryv.templating.jinja.server.transport.http import CAPABILITIES


def handle(op: str, body: str) -> str:
    """The answer body for one request body, or a render error the caller reports."""
    if op == "info":
        return json.dumps(
            {
                "kind": "TEMPLATE_SERVER",
                "name": "jinja",
                "version": __version__,
                "protocolVersion": TEMPLATE_PROTOCOL_VERSION,
                "ready": True,
                "capabilities": list(CAPABILITIES),
            }
        )
    if op == "analysis":
        analysis = TemplateAnalysisRequest.model_validate_json(body)
        return analyze_snapshot(analysis.snapshot).model_dump_json()
    if op == "render":
        parsed = TemplateRenderRequest.model_validate_json(body)
        # The supplied immutable snapshot is analyzed before it runs, as the HTTP endpoint does.
        analyze_snapshot(parsed.snapshot)
        template = compiled_template(parsed.snapshot)
        context = JsonObjectView(parse_json_object(parsed.context.root, "render context"))
        return TemplateRenderResult(
            request_id=parsed.request_id,
            identity=parsed.identity,
            content=template.render(context),
        ).model_dump_json()
    raise ValueError(f"unknown operation {op!r}")


def _read_request(stream: BinaryIO) -> tuple[int, str, str] | None:
    header = stream.readline()
    if not header:
        return None
    parts = header.decode("utf-8").split()
    if len(parts) != 4 or parts[0] != "REQ":
        raise ValueError(f"malformed request header {header[:80]!r}")
    if not parts[3].isascii() or not parts[3].isdecimal():
        raise ValueError("invalid request byte count")
    size = int(parts[3])
    body = stream.read(size)
    if len(body) != size:
        raise ValueError("request body ended early")
    if stream.read(1) != b"\n":
        raise ValueError("request body must end with a newline")
    return int(parts[1]), parts[2], body.decode("utf-8")


def _write_response(stream: BinaryIO, request_id: int, ok: bool, body: str) -> None:
    data = body.encode("utf-8")
    stream.write(f"RES {request_id} {'ok' if ok else 'err'} {len(data)}\n".encode("ascii"))
    stream.write(data)
    stream.write(b"\n")
    stream.flush()


def serve_stdio(source: BinaryIO, sink: BinaryIO) -> None:
    """Answer requests until the client closes its end."""
    while True:
        request = _read_request(source)
        if request is None:
            return
        request_id, op, body = request
        try:
            _write_response(sink, request_id, True, handle(op, body))
        except RENDER_ERRORS as exc:
            _write_response(sink, request_id, False, describe_render_error(exc))
