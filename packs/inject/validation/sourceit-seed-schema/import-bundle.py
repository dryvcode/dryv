"""Load reviewed SourceIt CSVs into a consumer's local PostgreSQL exchange table."""

import argparse
import csv
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


def identifier(name: str) -> str:
    if not IDENTIFIER.fullmatch(name):
        raise ValueError(f"Invalid PostgreSQL identifier: {name!r}")
    return f'"{name}"'


def stage_csv(inputs: list[Path], output: Path, columns: list[str], required: set[str]) -> None:
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for path in inputs:
            with path.open(encoding="utf-8-sig", newline="") as source:
                reader = csv.DictReader(source, strict=True)
                header = reader.fieldnames or []
                if len(header) != len(set(header)) or set(header) - set(columns) or required - set(header):
                    raise ValueError(f"{path.name}: header does not match the generated exchange schema")
                for row in reader:
                    if None in row or None in row.values():
                        raise ValueError(f"{path.name}:{reader.line_num}: wrong column count")
                    if any(not row[column].strip() for column in required):
                        raise ValueError(f"{path.name}:{reader.line_num}: required value is blank")
                    writer.writerow(row)


def load(project: Path, bundle: Path, inputs: list[Path], apply: bool) -> None:
    settings = json.loads((project / "dryv/sourceit/project.json").read_text())["local_import"]
    database = settings["database"]
    identifier(database)
    namespace, table = settings["table"].split(".")
    qualified = f"{identifier(namespace)}.{identifier(table)}"
    document = json.loads((bundle / "schemas/database" / f"{namespace}.schema.json").read_text())
    schema = document["$defs"][table]
    if schema["x-table"] != settings["table"] or not schema["x-seedable"]:
        raise ValueError("The bundle does not contain the configured seedable table")
    columns = schema["x-seed"]["columns"]
    keys = schema["x-naturalKey"]
    if not keys or not set(keys) <= set(columns):
        raise ValueError("The target must have a natural key in its CSV columns")
    header = ", ".join(map(identifier, columns))
    conflict = ", ".join(map(identifier, keys))
    updates = [identifier(column) for column in columns if column not in keys]
    assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in updates)
    changed = " OR ".join(f"target.{column} IS DISTINCT FROM EXCLUDED.{column}" for column in updates)
    action = f"DO UPDATE SET {assignments} WHERE {changed}" if updates else "DO NOTHING"

    snapshot = (bundle / "postgres/schema.sql").read_text()
    declared = re.findall(r'(?m)^CREATE TABLE ("[a-z0-9_]+"\."[a-z0-9_]+") \(', snapshot)
    if declared != [qualified]:
        raise ValueError("Generate a PostgreSQL snapshot containing only the configured exchange table")
    # The main database already owns the namespace and extensions. Bootstrap the exchange table only.
    snapshot = re.sub(r'(?m)^CREATE EXTENSION IF NOT EXISTS "[a-z0-9_]+";\n', "", snapshot)
    snapshot = snapshot.replace(
        f"CREATE SCHEMA {identifier(namespace)};", f"CREATE SCHEMA IF NOT EXISTS {identifier(namespace)};"
    )

    with TemporaryDirectory(prefix="sourceit-import-", dir="/tmp") as temporary:
        staged = Path(temporary) / "incoming.csv"
        stage_csv(inputs, staged, columns, set(schema["x-seed"]["required"]) | set(keys))
        final = "COMMIT" if apply else "ROLLBACK"
        sql = rf"""BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SELECT current_database() = '{database}' AS correct_database \gset
\if :correct_database
\else
SELECT 1 / 0;
\endif
DO $$ BEGIN PERFORM pg_advisory_xact_lock(hashtext('sourceit import {qualified}')); END $$;
SELECT to_regclass('{qualified}') IS NULL AS bootstrap \gset
\if :bootstrap
{snapshot}
\endif
CREATE TEMP TABLE sourceit_incoming (LIKE {qualified} INCLUDING ALL) ON COMMIT DROP;
\copy pg_temp.sourceit_incoming ({header}) FROM '{staged}' WITH (FORMAT csv, HEADER true)
WITH written AS (
    INSERT INTO {qualified} AS target ({header})
    SELECT {header} FROM pg_temp.sourceit_incoming
    ON CONFLICT ({conflict}) {action}
    RETURNING 1
)
SELECT (SELECT count(*) FROM pg_temp.sourceit_incoming) AS input_rows,
       count(*) AS inserted_or_updated FROM written;
{final};
"""
        subprocess.run(
            [
                "psql",
                "-X",
                "-w",
                "-h",
                "127.0.0.1",
                "-p",
                "5432",
                "-U",
                "postgres",
                "-d",
                database,
                "-v",
                "ON_ERROR_STOP=1",
            ],
            input=sql,
            text=True,
            check=True,
            env={**os.environ, "PGHOSTADDR": "127.0.0.1"},
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="commit to the configured local database")
    parser.add_argument("--csv", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    load(args.project.resolve(), args.bundle.resolve(), args.csv, args.apply)
