#!/usr/bin/env bash
# Generation behaviour: the committed IR matches the contract, output is deterministic,
# and unsupported contracts stop generation with a message naming the cause.
#   usage: generation.sh <repository> <rendered project>
set -euo pipefail
repo="$1"
project="$2"
compiler="$repo/source/plugins/authoring/python/compiler/.venv/bin/python"
cli=(bun "$repo/source/cli/bin/dryv.ts")
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT

compile() { # <contract> <output>
  "$compiler" -c '
import sys
from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
ir = compile_ir(capture_author_entrypoint(sys.argv[1], python_executable=sys.executable).state)
open(sys.argv[2], "w").write(ir.model_dump_json(by_alias=True, exclude_none=True, indent=2) + "\n")
' "$1" "$2"
}

fresh() { # <directory> <ir>: a clean project with the same packs and configuration
  mkdir -p "$1"
  cp -r "$project/packs" "$project/dryv.yaml" "$project/pyproject.toml" "$1/"
  cp "$2" "$1/dryv.ir.yaml"
  git -C "$1" init -q
  git -C "$1" add -A
  "${cli[@]}" trust --root "$1" --yes >/dev/null
}

generate() { # <directory>
  (cd "$1" && "${cli[@]}" generate --yes --api "$DRYV_API_URL" 2>&1)
}

compile "$project/contracts/author.py" "$scratch/author.ir.yaml"
diff -q "$scratch/author.ir.yaml" "$project/dryv.ir.yaml" >/dev/null ||
  { echo "tests/fixture/dryv.ir.yaml is stale: recompile contracts/author.py" >&2; exit 1; }
echo "ok: committed IR matches the contract"

for name in first second; do
  fresh "$scratch/$name" "$project/dryv.ir.yaml"
  generate "$scratch/$name" >/dev/null
done
diff -r "$scratch/first/_generated" "$scratch/second/_generated"
echo "ok: two clean generations are byte-identical"

(cd "$scratch/first" && "${cli[@]}" generate --check --api "$DRYV_API_URL" >/dev/null 2>&1) ||
  { echo "a second generation, with actions, still reports changes" >&2; exit 1; }
echo "ok: generating again with actions changes nothing"

refused() { # <contract> <expected message>
  local name="${1%.py}"
  compile "$project/contracts/$1" "$scratch/$name.ir.yaml"
  fresh "$scratch/$name" "$scratch/$name.ir.yaml"
  local output
  if output="$(generate "$scratch/$name")"; then
    echo "$1 should have been refused" >&2
    exit 1
  fi
  grep -qF "$2" <<<"$output" || { echo "$output" >&2; exit 1; }
  test ! -e "$scratch/$name/_generated" ||
    { echo "$1: files were written despite the failure" >&2; exit 1; }
  echo "ok: refused, naming $2"
}

refused unsupported_type.py "unsupported type: field library.Choice.value"
refused unsupported_binding.py "unsupported form binding: operation library.Send input name"
