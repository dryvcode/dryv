"""Stage a NestJS/TypeORM HTTP proof without touching an application workspace."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import yaml

parser = argparse.ArgumentParser()
parser.add_argument("--packs-root", type=Path, required=True)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
root = Path(__file__).absolute().parents[4]
if args.out.exists():
    raise SystemExit("Choose a fresh proof directory.")
args.out.mkdir(parents=True)
for source, name in [
    (args.packs_root / "packs/inject/backend/nestjs", "server"),
    (root / "sdk/_examples/packs/nestjs-persistence", "repository"),
    (root / "sdk/_examples/packs/class-validator", "dtos"),
]:
    shutil.copytree(
        source, args.out / "packs" / name, ignore=shutil.ignore_patterns("tests")
    )
ir = yaml.safe_load(
    (
        root / "sdk/_examples/packs/nestjs-persistence/tests/fixture/dryv.ir.yaml"
    ).read_text()
)
ir["applications"] = {
    "Proof": {
        "groups": [{"$ref": "#/groups/reference"}],
        "provides": [{"$ref": "#/operations/reference.List"}],
    }
}
ir["properties"]["temporal"] = {
    "reference.CalendarDate": {"group": {"$ref": "#/groups/reference"}, "kind": "date"}
}
op = ir["operations"]["reference.List"]
op["input"]["fields"].append(
    {"name": "on", "value": {"$ref": "#/properties/temporal/reference.CalendarDate"}}
)
op["facets"]["http"]["inputs"].append(
    {
        "port": {
            "$ref": "#/operations/reference.List",
            "direction": "input",
            "field": "on",
        },
        "source": {"kind": "query", "name": "on"},
    }
)
(args.out / "dryv.ir.yaml").write_text(yaml.safe_dump(ir, sort_keys=False))
(args.out / "dryv.yaml").write_text("""version: dryv/v1alpha1
sources:
  authoring:
    main: {type: ir, path: dryv.ir.yaml}
  packs:
    local: {path: packs}
destinations:
  dtos: {path: out/dtos}
  repository: {path: out/repository, imports: {path: out/repository, prefix: '#runtime/'}}
  server: {path: out/server, imports: {path: out/server, prefix: '#server/'}, choose: {js.package_manager: bun}}
  app: {path: out/app, imports: {path: out/app, prefix: '#app/'}, choose: {js.package_manager: bun}}
  tests: {path: out/tests, choose: {js.package_manager: bun}}
  package: {path: out/package, choose: {js.package_manager: bun}}
authoring:
  source: {$ref: '#/sources/authoring/main'}
packs:
  dtos:
    source: {$ref: '#/sources/packs/local', path: dtos}
    destination: {$ref: '#/destinations/dtos'}
  repository:
    source: {$ref: '#/sources/packs/local', path: repository}
    destination: {$ref: '#/destinations/repository'}
    bind: {schema.validation: {$ref: '#/packs/dtos'}}
  server:
    source: {$ref: '#/sources/packs/local', path: server}
    destination: {$ref: '#/destinations/server'}
    destinations:
      app: {$ref: '#/destinations/app'}
      test: {$ref: '#/destinations/tests'}
      test-app: {$ref: '#/destinations/tests'}
      package: {$ref: '#/destinations/package'}
    bind:
      schema.validation: {$ref: '#/packs/dtos'}
      operation.usecase: {$ref: '#/packs/repository'}
""")
paths = {
    "#root/*": ["./*"],
    "#runtime/*": ["./out/repository/*"],
    "#server/*": ["./out/server/*"],
    "#app/*": ["./out/app/*"],
}
(args.out / "package.json").write_text(
    json.dumps(
        {
            "name": "dryv-nestjs-api-proof",
            "private": True,
            "type": "module",
            "imports": {key: value[0] for key, value in paths.items()},
            "devDependencies": {
                "@types/bun": "^1",
                "@nestjs/common": "^11",
                "@nestjs/core": "^11",
                "@nestjs/platform-express": "^11",
                "@nestjs/testing": "^11",
                "@nestjs/typeorm": "^11",
                "typeorm": "^0.3",
                "pg": "^8",
                "class-transformer": "^0.5",
                "class-validator": "^0.14",
                "reflect-metadata": "^0.2",
                "rxjs": "^7",
                "typescript": "^5.9",
            },
        }
    )
)
(args.out / "tsconfig.json").write_text(
    json.dumps(
        {
            "compilerOptions": {
                "target": "ES2022",
                "module": "ESNext",
                "moduleResolution": "bundler",
                "strict": True,
                "noEmit": True,
                "allowImportingTsExtensions": True,
                "skipLibCheck": True,
                "experimentalDecorators": True,
                "emitDecoratorMetadata": True,
                "types": ["bun"],
                "paths": paths,
            },
            "include": [
                "api.test.ts",
                "out/server",
                "out/app",
                "out/dtos",
                "out/repository",
            ],
        }
    )
)
shutil.copyfile(Path(__file__).with_name("api.proof.ts"), args.out / "api.test.ts")
subprocess.run(["git", "init", "-q"], cwd=args.out, check=True)
subprocess.run(["git", "add", "-A"], cwd=args.out, check=True)
print(args.out)
