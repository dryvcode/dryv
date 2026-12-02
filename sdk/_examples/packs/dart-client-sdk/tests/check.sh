#!/usr/bin/env bash
# Analyze the generated Dart client with strict casts and inference.
set -euo pipefail
if ! command -v dart >/dev/null; then
  echo "dart is not installed; skipping" >&2
  exit 0
fi
cd out
dart pub get >/dev/null
dart format --output=none --set-exit-if-changed lib >/dev/null || dart format lib >/dev/null
dart analyze

dart --packages=.dart_tool/package_config.json run ../response_proof.dart
