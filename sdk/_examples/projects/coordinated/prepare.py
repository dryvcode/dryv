"""Copy sanitized inputs and common packs to an unused, project-relative scratch root."""
from pathlib import Path
import shutil
import sys

fixture = Path(__file__).resolve().parent
target = Path(sys.argv[1]).resolve()
if target.exists():
    raise SystemExit("choose an unused output directory; existing files are never replaced")
target.mkdir(parents=True)
for name in ("dryv.yaml", "reporting.ir.yaml"):
    shutil.copyfile(fixture / name, target / name)
shutil.copyfile(fixture / "expected.ir.yaml", target / "main.ir.yaml")
shutil.copytree(fixture / "packs", target / "packs")
for name in ("store-foundation", "postgresql"):
    shutil.copytree(fixture.parent.parent / "packs" / name, target / "packs" / name)
print(target)
