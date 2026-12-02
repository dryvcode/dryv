"""Stage an isolated SDK proof using the explicitly selected official packs checkout."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--packs-root", type=Path, required=True)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
root = Path(__file__).absolute().parents[4]
if args.out.exists():
    raise SystemExit(
        "Choose a fresh proof directory; existing files are never removed."
    )
args.out.mkdir(parents=True)
shutil.copytree(
    args.packs_root / "packs/unit/clients/ts-api-client",
    args.out / "packs/client",
    ignore=shutil.ignore_patterns("tests"),
)
shutil.copyfile(
    root / "sdk/_examples/packs/dart-client-sdk/tests/fixture/dryv.ir.yaml",
    args.out / "dryv.ir.yaml",
)
(args.out / "dryv.yaml").write_text("""version: dryv/v1alpha1
sources:
  authoring:
    main: {type: ir, path: dryv.ir.yaml}
  packs:
    local: {path: packs}
destinations:
  client:
    path: out
    choose: {js.package_manager: bun}
authoring:
  source: {$ref: '#/sources/authoring/main'}
packs:
  client:
    source: {$ref: '#/sources/packs/local', path: client}
    destination: {$ref: '#/destinations/client'}
    inputs: {package_name: '@proof/api', package_private: true}
""")
(args.out / "package.json").write_text(
    json.dumps(
        {
            "name": "dryv-shared-response-proof",
            "private": True,
            "type": "module",
            "imports": {"#proof/*": "./out/src/*"},
            "devDependencies": {"typescript": "^5.9"},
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
                "paths": {"#proof/*": ["./out/src/*"]},
            },
            "include": ["out/src", "proof.ts"],
        }
    )
)
(
    args.out / "proof.ts"
).write_text("""import type { Response, LocalizedText, Labels, Translations, Section, GeoJson } from '#proof/index';
const localized = {text:'Karibu',language:'sw',isFallback:false,direction:'ltr'} satisfies LocalizedText;
const labels = {KE:'Kenya'} satisfies Labels;
const translations = {sw:localized} satisfies Translations;
const section = {heading:localized, labels} satisfies Section;
const geometry = {type:'Point',coordinates:[36.8,-1.3]} satisfies GeoJson;
const response = {title:localized,labels,translations,sections:[section],location:geometry} satisfies Response;
// @ts-expect-error map values preserve their scalar contract
const invalidLabels: Labels = {KE: false};
// @ts-expect-error GeoJSON discriminants preserve coordinate shape
const invalidGeometry: GeoJson = {type:'Point',coordinates:[[36,1]]};
void [response, invalidLabels, invalidGeometry];
""")
subprocess.run(["git", "init", "-q"], cwd=args.out, check=True)
subprocess.run(["git", "add", "-A"], cwd=args.out, check=True)
print(args.out)
