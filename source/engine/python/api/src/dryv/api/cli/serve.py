"""Lightweight executable entry point for the Dryv API server."""

from __future__ import annotations

import argparse
import errno
import logging
import os
from pathlib import Path

from aiohttp import web
from dryv.engine.runtime import create_engine

from dryv.api.cli.port_owner import address_in_use_message
from dryv.api.engine import (
    EngineFactoryError,
    EnginePort,
    TemplateRendererAdapter,
    TemplateRendererConfigurationError,
    default_template_server_descriptor_paths,
    load_engine,
)
from dryv.api.server import DEFAULT_CLIENT_MAX_SIZE_BYTES, create_app
from dryv.api.server.limits import GenerationLimits
from dryv.api.server.observability import configure_logging, log, log_routes
from dryv.api.server.tracing import NullUsageRecorder, UsageRecorder

_DEFAULT_ENGINE_FACTORY = "dryv.engine.runtime:create_engine"
_MIB = 1024 * 1024
_DEFAULT_MAX_REQUEST_SIZE_MB = DEFAULT_CLIENT_MAX_SIZE_BYTES // _MIB


def _env_flag(name: str) -> bool:
    value = os.environ.get(name, "").strip().lower()
    return value in {"1", "true", "yes", "on"}


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dryv-api")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the Dryv API server")
    serve.add_argument(
        "--concurrent-generations",
        type=_positive_int,
        default=os.environ.get("DRYV_API_CONCURRENT_GENERATIONS", "2"),
        help="maximum generations running at once (env: DRYV_API_CONCURRENT_GENERATIONS)",
    )
    serve.add_argument(
        "--generation-timeout-seconds",
        type=_positive_int,
        default=os.environ.get("DRYV_API_GENERATION_TIMEOUT_SECONDS", "300"),
    )
    serve.add_argument(
        "--engine-factory",
        default=_DEFAULT_ENGINE_FACTORY,
        help=(
            "Python factory in module:callable form returning EnginePort "
            f"(default: {_DEFAULT_ENGINE_FACTORY})"
        ),
    )
    serve.add_argument(
        "--template-server",
        action="append",
        default=[],
        metavar="DESCRIPTOR",
        help=(
            "path to a dryv.server.yaml server manifest; "
            "repeatable. The source checkout's Jinja and Handlebars registry is used by default."
        ),
    )
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8750)
    serve.add_argument(
        "--max-request-size-mb",
        type=_positive_int,
        default=os.environ.get(
            "DRYV_API_MAX_REQUEST_SIZE_MB",
            str(_DEFAULT_MAX_REQUEST_SIZE_MB),
        ),
        metavar="MIB",
        help=(
            "maximum HTTP request body size in MiB "
            f"(default: {_DEFAULT_MAX_REQUEST_SIZE_MB}; env: DRYV_API_MAX_REQUEST_SIZE_MB)"
        ),
    )
    serve.add_argument(
        "--projection-workers",
        type=int,
        default=None,
        metavar="N",
        help=(
            "worker processes for template context projection on large generations "
            "(default: off, 0 or 1 projects in the Engine process; about 4%% faster on a 5000-artifact "
            "project for about 700 MB; try min(4, CPUs - 1); "
            "env: DRYV_ENGINE_PROJECTION_WORKERS)"
        ),
    )
    serve.add_argument(
        "--debug",
        action="store_true",
        default=_env_flag("DRYV_API_DEBUG"),
        help="enable verbose request, WebSocket, renderer, and exception diagnostics",
    )
    serve.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors in Dryv API console logs",
    )
    return parser


def _configured_renderer(paths: list[str]) -> TemplateRendererAdapter | None:
    selected: tuple[str | Path, ...] = (
        tuple(paths) if paths else default_template_server_descriptor_paths()
    )
    if not selected:
        return None
    return TemplateRendererAdapter.from_descriptor_paths(selected)


async def _close(recorder: UsageRecorder) -> None:
    recorder.close()


def _aiohttp_banner(message: str) -> None:
    for line in message.splitlines():
        cleaned = line.strip().strip("=").strip()
        if cleaned:
            log(logging.INFO, "Bootstrap", cleaned)


def main() -> None:
    args = _parser().parse_args()
    if args.command != "serve":
        raise RuntimeError(f"unsupported command {args.command!r}")

    configure_logging(debug=bool(args.debug), color=False if args.no_color else None)
    log(logging.INFO, "Bootstrap", "Starting Dryv API")
    if args.debug:
        log(logging.DEBUG, "Bootstrap", "Debug logging enabled")

    renderer: TemplateRendererAdapter | None = None
    engine: EnginePort
    try:
        if args.engine_factory == _DEFAULT_ENGINE_FACTORY:
            renderer = _configured_renderer(args.template_server)
            engine = create_engine(renderer, projection_workers=args.projection_workers)
        else:
            engine = load_engine(args.engine_factory)
    except (EngineFactoryError, TemplateRendererConfigurationError, ValueError) as exc:
        log(logging.ERROR, "Bootstrap", "%s", str(exc) or type(exc).__name__)
        raise SystemExit(1) from None

    max_request_size_mb = int(args.max_request_size_mb)
    limits = GenerationLimits(
        concurrent_generations=args.concurrent_generations,
        generation_timeout_seconds=args.generation_timeout_seconds,
    )
    recorder: UsageRecorder = NullUsageRecorder()
    app = create_app(
        engine,
        template_renderer=renderer,
        client_max_size=max_request_size_mb * _MIB,
        generation_limits=limits,
        usage_recorder=recorder,
    )
    app.on_cleanup.append(lambda _app: _close(recorder))
    log_routes(app)
    server_url = f"http://{args.host}:{args.port}"
    log(
        logging.INFO,
        "Bootstrap",
        "API server endpoint",
        details=(
            ("url", server_url),
            ("discovery", f"{server_url}/"),
            ("max body", f"{max_request_size_mb} MiB"),
        ),
    )
    if renderer is None and args.engine_factory == _DEFAULT_ENGINE_FACTORY:
        log(logging.INFO, "Renderer", "No template servers configured")

    try:
        web.run_app(
            app,
            host=args.host,
            port=args.port,
            access_log=None,
            print=_aiohttp_banner,
        )
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            log(
                logging.ERROR,
                "Bootstrap",
                "Cannot bind %s: %s",
                server_url,
                address_in_use_message(args.host, args.port, server_url),
            )
            raise SystemExit(1) from None
        log(
            logging.ERROR,
            "Bootstrap",
            "%s",
            str(exc) or type(exc).__name__,
            exc_info=bool(args.debug),
        )
        raise SystemExit(1) from None
    except Exception as exc:
        log(
            logging.ERROR,
            "Bootstrap",
            "Server startup failed — %s",
            str(exc) or type(exc).__name__,
            exc_info=bool(args.debug),
        )
        raise SystemExit(1) from None
