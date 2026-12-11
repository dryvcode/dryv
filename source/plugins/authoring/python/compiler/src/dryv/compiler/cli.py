from __future__ import annotations

import argparse
import json
import signal
import sys
from collections.abc import Sequence
from threading import Thread

from dryv.compiler.contracts.json import JsonValue
from dryv.compiler.modules.execution import inspect_python_environment
from dryv.compiler.modules.protocol import (
    AuthoringServerMessage,
    CancellationToken,
    CancelRequest,
    CompileRequest,
    ErrorMessage,
    encode_message,
    parse_client_message_text,
    stream_compile,
)

from .version import (
    COMPILER_VERSION,
    SUPPORTED_AUTHORING_PROTOCOLS,
    SUPPORTED_RUNTIME_IR_VERSIONS,
)


def _emit(message: AuthoringServerMessage) -> None:
    sys.stdout.write(encode_message(message))
    sys.stdout.write("\n")
    sys.stdout.flush()


def _install_signal_cancellation(token: CancellationToken) -> None:
    def cancel(_signum: int, _frame: object) -> None:
        token.cancel()

    signal.signal(signal.SIGINT, cancel)
    signal.signal(signal.SIGTERM, cancel)


def _watch_stdin_cancellation(session_id: str, token: CancellationToken) -> None:
    for raw in sys.stdin:
        if not raw.strip():
            continue
        try:
            message = parse_client_message_text(raw)
        except ValueError:
            continue
        if isinstance(message, CancelRequest) and message.session_id == session_id:
            token.cancel()
            return


def _run_request(request: CompileRequest, *, watch_stdin: bool) -> int:
    token = CancellationToken()
    _install_signal_cancellation(token)
    if watch_stdin:
        Thread(
            target=_watch_stdin_cancellation,
            args=(request.session_id, token),
            daemon=True,
        ).start()
    return 0 if stream_compile(request, _emit, cancellation=token) else 1


def _stdio() -> int:
    first = sys.stdin.readline()
    if not first:
        sys.stderr.write("dryv-py stdio expected a compile.request JSONL message\n")
        return 2
    try:
        message = parse_client_message_text(first)
    except ValueError as exc:
        _emit(ErrorMessage(session_id="unknown", code="PROTOCOL_ERROR", message=str(exc)))
        return 2
    if not isinstance(message, CompileRequest):
        _emit(
            ErrorMessage(
                session_id=message.session_id,
                code="PROTOCOL_ERROR",
                message="first stdio message must be compile.request",
            )
        )
        return 2
    return _run_request(message, watch_stdin=True)


def _compile(
    *,
    entrypoint: str,
    session_id: str,
    batch_size: int,
    protocol: str,
    runtime_ir: str,
) -> int:
    request = CompileRequest(
        session_id=session_id,
        entrypoint=entrypoint,
        protocol_versions=(protocol,),
        runtime_ir_versions=(runtime_ir,),
        batch_size=batch_size,
    )
    return _run_request(request, watch_stdin=False)


def _doctor(entrypoint: str) -> int:
    report = inspect_python_environment(entrypoint)
    value: dict[str, JsonValue] = {
        "status": report.status.value,
        "pythonExecutable": report.python_executable,
        "pythonVersion": report.python_version,
        "projectRoot": report.project_root,
        "entrypoint": report.entrypoint,
        "virtualEnvironment": report.virtual_environment,
        "authorVersion": report.author_version,
    }
    if report.message is not None:
        value["message"] = report.message
    sys.stdout.write(json.dumps(value, sort_keys=True, separators=(",", ":")))
    sys.stdout.write("\n")
    return 0 if report.status.value == "READY" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dryv-py")
    parser.add_argument("--version", action="version", version=COMPILER_VERSION)
    commands = parser.add_subparsers(dest="command", required=True)

    compile_parser = commands.add_parser("compile", help="compile one Python authoring entrypoint")
    compile_parser.add_argument("entrypoint")
    compile_parser.add_argument("--session-id", default="standalone")
    compile_parser.add_argument("--batch-size", type=int, default=64)
    compile_parser.add_argument("--protocol", default=SUPPORTED_AUTHORING_PROTOCOLS[0])
    compile_parser.add_argument("--runtime-ir", default=SUPPORTED_RUNTIME_IR_VERSIONS[0])

    commands.add_parser("stdio", help="serve one machine-readable JSONL compile session on stdio")
    doctor_parser = commands.add_parser("doctor", help="inspect the Python authoring environment")
    doctor_parser.add_argument("entrypoint")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = str(args.command)
    if command == "compile":
        return _compile(
            entrypoint=str(args.entrypoint),
            session_id=str(args.session_id),
            batch_size=int(args.batch_size),
            protocol=str(args.protocol),
            runtime_ir=str(args.runtime_ir),
        )
    if command == "stdio":
        return _stdio()
    if command == "doctor":
        return _doctor(str(args.entrypoint))
    parser.error(f"unsupported command: {command}")
