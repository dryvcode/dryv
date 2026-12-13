"""Process entry point for the Jinja template server."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from dryv.templating.jinja.server.stdio import serve_stdio


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="dryv-jinja",
        description="Answer template protocol requests on standard input and output.",
    )
    parser.add_argument("command", nargs="?", choices=("stdio",), default="stdio")
    parser.parse_args(argv)
    serve_stdio(sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
