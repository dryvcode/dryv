#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")/.."
exec bun source/sdk/commands/orchestrate.ts "$@"
