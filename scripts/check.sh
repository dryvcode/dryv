#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")/.."
for runtime in bun node deno; do
  if command -v "$runtime" >/dev/null 2>&1; then
    if [ "$runtime" = deno ]; then
      exec deno run -A source/sdk/commands/launch.mjs "$@"
    fi
    exec "$runtime" source/sdk/commands/launch.mjs "$@"
  fi
done
echo "Requires Node >=22.18.0, Bun >=1.4.2 or Deno >=2.5.6." >&2
exit 1
