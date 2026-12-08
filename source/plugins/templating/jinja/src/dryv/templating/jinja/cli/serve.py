"""Lightweight process entry point for the Jinja template server."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from aiohttp import web

from dryv.templating.jinja.server import create_app


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dryv-jinja")
    subcommands = parser.add_subparsers(dest="command", required=True)
    serve = subcommands.add_parser("serve", help="run the Dryv Jinja template server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    subcommands.add_parser(
        "stdio",
        help="answer template protocol requests on standard input and output (no port)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    if args.command == "serve":
        web.run_app(create_app(), host=args.host, port=args.port)
        return
    if args.command == "stdio":
        import sys

        from dryv.templating.jinja.server.stdio import serve_stdio

        serve_stdio(sys.stdin.buffer, sys.stdout.buffer)
        return
    raise RuntimeError(f"unsupported command: {args.command}")


if __name__ == "__main__":
    main()
