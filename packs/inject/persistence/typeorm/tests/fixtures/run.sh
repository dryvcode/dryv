#!/bin/sh
# Generate the use cases for contract.py, typecheck them and run behavior.spec.ts on pg-mem.
# Needs network once (npm packages) and a Dryv Engine; from the repository root:
#   sh packs/inject/persistence/typeorm/tests/fixtures/run.sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../../../../.." && pwd)
work=${1:-$(mktemp -d)}
state="$work/state"; mkdir -p "$state" "$work/ts"
export XDG_STATE_HOME="$state"
(cd "$root/source/plugins/authoring/python/compiler" && .venv/bin/python "$here/contract.py") > "$work/ir.json"
python3 "$here/project.py" "$work/ir.json" "$work/project"
cli="bun $root/source/cli/bin/dryv.ts"
(cd "$work/project" && $cli trust --root . --yes && $cli generate --yes || true)
cp "$here"/behavior.spec.ts "$here"/tsconfig.json "$here"/vitest.config.ts "$work/ts/"
rm -rf "$work/ts/gen"; mkdir -p "$work/ts/gen"; cp -r "$work/project/out/src/"* "$work/ts/gen/"
rm -rf "$work/ts/gen/node_modules" "$work/ts/gen/package.json" "$work/ts/gen/pnpm-"*
cd "$work/ts"
[ -d node_modules ] || { echo '{"private":true}' > package.json; bun add typeorm@0.3 reflect-metadata pg-mem@3 pg@8 typescript@5 vitest@3 @types/node @nestjs/common@11 @nestjs/typeorm rxjs; }
node_modules/.bin/tsc -p .
node_modules/.bin/vitest run
