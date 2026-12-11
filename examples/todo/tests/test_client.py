"""The generated TypeScript client against the real server."""

import socket
import subprocess
import threading
import time
from pathlib import Path

import uvicorn

from app.main import create_app

ROOT = Path(__file__).resolve().parent.parent


def test_generated_client(tmp_path: Path) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    app = create_app(tmp_path / "todo.db")
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            assert time.monotonic() < deadline, "the server did not start"
            time.sleep(0.05)
        result = subprocess.run(
            ["bun", "tests/client.ts", f"http://127.0.0.1:{port}"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stderr
    finally:
        server.should_exit = True
        thread.join(timeout=10)
