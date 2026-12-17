#!/bin/sh
# Generate the use cases and FastAPI service for contract.py, typecheck them with pyright and run
# the tests on SQLite. Needs network once (pip packages) and a Dryv Engine; from the repository root:
#   sh packs/unit/persistence/sqlalchemy-models/tests/fixtures/run.sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../../../../.." && pwd)
work=${1:-$(mktemp -d)}
mkdir -p "$work/state"
export XDG_STATE_HOME="$work/state"
(cd "$root/source/plugins/authoring/python/compiler" && .venv/bin/python "$here/contract.py") > "$work/ir.json"
python3 "$here/project.py" "$work/ir.json" "$work/project"
cli="bun $root/source/cli/bin/dryv.ts"
(cd "$work/project" && $cli trust --root . --yes && $cli generate --yes --conflicts overwrite)
[ -d "$work/venv" ] || {
  uv venv -q "$work/venv"
  uv pip install -q --python "$work/venv/bin/python" "sqlalchemy[asyncio]>=2" aiosqlite pytest pytest-asyncio pyright fastapi httpx pydantic
}
cp "$here"/test_*.py "$here/pytest.ini" "$work/project/"
cd "$work/project"
export PYTHONPATH="$PWD/out/models/src:$PWD/out"
"$work/venv/bin/pyright" --pythonpath "$work/venv/bin/python" out/models/src/dryv_entities/usecases
"$work/venv/bin/python" -m pytest -q test_usecases.py test_api.py
