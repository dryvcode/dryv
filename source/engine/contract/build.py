"""Generate the Python packages `dryv_engine_stdio.py` imports, using the Engine in this process.

Setup runs this, so serving the Engine needs no CLI and no workspace trust.
"""

import argparse
import asyncio
import shutil
from pathlib import Path

from dryv.api.engine import (
    TemplateRendererAdapter,
    default_template_server_descriptor_paths,
)
from dryv.engine.contracts.engine.files import TextFile, VirtualWorkspace
from dryv.engine.contracts.engine.requests import EngineProject, GenerateRequest
from dryv.engine.runtime import DryvEngine

CONTRACT = Path(__file__).resolve().parent
PACKS = CONTRACT.parents[2] / "packs"
PACKAGES = ("generated/python-types/", "generated/python-server/")
# Tool output that can sit beside pack sources.
CACHES = {"__pycache__", ".gradle", "node_modules", ".mypy_cache", ".pytest_cache", ".ruff_cache"}


def project_files() -> list[TextFile]:
    """The contract and the packs, laid out as `dryv.yaml` names them."""
    paths = {name: CONTRACT / name for name in ("dryv.yaml", "dryv.ir.yaml")}
    paths |= {
        f"packs/{file.relative_to(PACKS).as_posix()}": file
        for file in sorted(PACKS.rglob("*"))
        if file.is_file() and CACHES.isdisjoint(file.parts)
    }
    return [
        TextFile(path=name, content=file.read_text(encoding="utf-8"))
        for name, file in paths.items()
    ]


async def build(template_servers: list[str]) -> None:
    renderer = TemplateRendererAdapter.from_descriptor_paths(
        template_servers or default_template_server_descriptor_paths()
    )
    try:
        result = await DryvEngine(renderer).generate(
            GenerateRequest(
                request_id="build",
                project=EngineProject(
                    entrypoint="dryv.yaml",
                    workspace=VirtualWorkspace(files=project_files()),
                )
            )
        )
    finally:
        await renderer.close()
    if not result.success:
        raise SystemExit("\n".join(str(item) for item in result.diagnostics))
    for package in PACKAGES:
        shutil.rmtree(CONTRACT / package, ignore_errors=True)
    for artifact in result.artifacts:
        if artifact.kind != "text" or not artifact.path.startswith(PACKAGES):
            continue
        target = CONTRACT / artifact.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(artifact.content, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--template-server", action="append", default=[], help="a server manifest"
    )
    asyncio.run(build(parser.parse_args().template_server))


if __name__ == "__main__":
    main()
