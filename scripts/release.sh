#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")/.."
exec sh scripts/check.sh --entry release "$@"
