"""Generate a SourceIt project bundle with a local Dryv checkout."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

PACK = Path(__file__).resolve().parent


def generate(project: Path, dryv: Path, output: Path, postgres: bool) -> None:
    if output.exists():
        raise FileExistsError(f"Choose a new bundle directory: {output}")
    inputs = project / "dryv/sourceit"
    settings = json.loads((inputs / "project.json").read_text())
    with TemporaryDirectory(prefix="sourceit-dryv-") as temporary:
        root = Path(temporary)
        shutil.copytree(
            project / "dryv/contracts", root / "dryv/contracts", ignore=shutil.ignore_patterns("node_modules")
        )
        shutil.copytree(PACK, root / "dryv/packs/sourceit", ignore=shutil.ignore_patterns("__pycache__"))
        (root / "dryv/package.json").write_text(
            '{"name":"sourceit-consumer-contracts","private":true,"type":"module","imports":{"#/*":"./contracts/*"}}\n'
        )
        modules = root / "dryv/node_modules/@dryvcode"
        modules.mkdir(parents=True)
        (modules / "author").symlink_to(dryv / "source/plugins/authoring/typescript/author")
        (root / ".gitignore").write_text("node_modules/\n")
        config = {
            "version": "dryv/v1alpha1",
            "workspace": {"path": "dryv"},
            "sources": {
                "authoring": {
                    "exchange": {
                        "type": "typescript",
                        "path": "dryv/contracts",
                        "entrypoint": "apps/sourceit.ts",
                    },
                },
                "packs": {"local": {"path": "dryv/packs"}},
            },
            "authoring": {
                "source": {"$ref": "#/sources/authoring/exchange"},
                "destination": {"$ref": "#/destinations/ir/compiled"},
            },
            "destinations": {
                "ir": {"compiled": {"path": "dryv/.dryv/ir/sourceit.yaml"}},
                "schemas": {"path": "output/schemas/database"},
            },
            "stores": {
                "main": {
                    "driver": "postgresql",
                    "database": "sourceit_exchange",
                    "runtime_env": "SOURCEIT_EXCHANGE_UNUSED_RUNTIME_URL",
                    "admin_env": "SOURCEIT_EXCHANGE_UNUSED_ADMIN_URL",
                }
            },
            "packs": {
                "table-schemas": {
                    "source": {"$ref": "#/sources/packs/local", "path": "sourceit"},
                    "store": {"$ref": "#/stores/main"},
                    "destination": {"$ref": "#/destinations/schemas"},
                },
            },
            "applications": {
                "exchange": {
                    "authoring": {"$ref": "#/sources/authoring/exchange"},
                    "application": {"$ref": "#/applications/" + settings["application"]},
                    "packs": [{"$ref": "#/packs/table-schemas"}],
                },
            },
        }
        if postgres:
            snapshot = PACK.parents[2] / "unit/persistence/postgres-snapshot"
            shutil.copytree(snapshot, root / "dryv/packs/postgres-snapshot")
            config["destinations"]["postgres"] = {"path": "output/postgres"}
            config["packs"]["postgres-snapshot"] = {
                "source": {"$ref": "#/sources/packs/local", "path": "postgres-snapshot"},
                "store": {"$ref": "#/stores/main"},
                "destination": {"$ref": "#/destinations/postgres"},
            }
            config["applications"]["exchange"]["packs"].append({"$ref": "#/packs/postgres-snapshot"})
        (root / "dryv.yaml").write_text(json.dumps(config, indent=2))
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        command = ["bun", "run", "dryvx"]
        for args in (["trust"], ["generate"]):
            subprocess.run([*command, *args, "--yes", "--root", str(root)], cwd=dryv, check=True)
        bundle = root / "output"
        if not list((bundle / "schemas/database").glob("*.schema.json")):
            raise RuntimeError("Dryv generated no table schemas")
        shutil.copy2(project / settings["code_glossary"], bundle / "schemas/codes.json")
        shutil.copytree(inputs / "inputs", bundle / "inputs")
        (bundle / "sourceit.yml").write_text("table_schemas: schemas/database\ncode_glossary: schemas/codes.json\n")
        shutil.copytree(bundle, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--dryv", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--postgres", action="store_true", help="include the exchange application's PostgreSQL snapshot"
    )
    args = parser.parse_args()
    generate(args.project.resolve(), args.dryv.resolve(), args.output.resolve(), args.postgres)
