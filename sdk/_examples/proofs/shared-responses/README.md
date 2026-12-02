# Shared response proof

Run `python3 prepare.py --packs-root /path/to/packs --out /tmp/a-fresh-proof` from this directory. The script stages the shared canonical response fixture and the explicitly selected official TypeScript SDK pack into a fresh Git workspace. It never modifies an existing project or deletes existing output. Trust and generate that workspace with the local CLI and a running development API, then run `bun install` and `bunx tsc -p tsconfig.json` there.

The typecheck verifies named localized text, scalar maps, maps of named localized objects, nested sections and discriminated GeoJSON. Expected-error assertions ensure invalid map values and coordinates fail typing. The matching Dart fixture executes serialization and nested decoding. These are generic response representations; fallback language choice and vocabulary validation remain project-owned.
