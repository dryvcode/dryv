"""Lifecycle for template-server processes started by the Dryv API."""

from __future__ import annotations

import asyncio
import os
from asyncio.subprocess import DEVNULL, Process
from dataclasses import dataclass
from pathlib import Path


class TemplateServerLaunchError(RuntimeError):
    pass


def _template_server_environment() -> dict[str, str]:
    """Return an isolated child environment for a template-server project."""

    environment = os.environ.copy()
    environment.pop("VIRTUAL_ENV", None)
    return environment


@dataclass(slots=True)
class TemplateServerProcess:
    command: tuple[str, ...]
    process: Process

    @classmethod
    async def start(
        cls,
        command: tuple[str, ...],
        *,
        cwd: Path,
    ) -> TemplateServerProcess:
        if not command:
            raise TemplateServerLaunchError("template server command must not be empty")
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=str(cwd),
                env=_template_server_environment(),
                stdout=DEVNULL,
            )
        except OSError as exc:
            raise TemplateServerLaunchError(
                f"could not start template server command {command[0]!r}: {exc}"
            ) from exc
        return cls(command=command, process=process)

    @property
    def returncode(self) -> int | None:
        return self.process.returncode

    async def stop(self) -> None:
        if self.process.returncode is not None:
            return
        self.process.terminate()
        try:
            await asyncio.wait_for(self.process.wait(), timeout=2.0)
        except TimeoutError:
            self.process.kill()
            await self.process.wait()
