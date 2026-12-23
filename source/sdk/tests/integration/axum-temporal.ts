#!/usr/bin/env bun
/** Compare clean builds and exercise each contract on its own migrated PostgreSQL database. */
import { deepStrictEqual } from "node:assert/strict";
import {
  cpSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { differences, snapshot } from "#repo/source/sdk/checks/examples.ts";
import { runPostgresFixture } from "./axum-postgres.ts";

const packs = resolve(import.meta.dir, "../../../../packs/unit");
const plan = "api/src/plans/log_list_entries.json";
const temporal = "types/src/log/temporal.rs";
const precisionChanges = [
  "api/src/plans/log_annotate.json",
  "api/src/plans/log_apply_note.json",
  plan,
  temporal,
];
let original: Map<string, string> | undefined;
const target = mkdtempSync(join(tmpdir(), "dryv-temporal-cargo-"));
try {
  for (const [limit, precision, changes] of [
    [50, "millisecond", []],
    [37, "millisecond", [plan]],
    [50, "second", precisionChanges],
    [50, "microsecond", precisionChanges],
    [50, "millisecond", []],
  ] as const) {
    console.log({ limit, precision });
    await runPostgresFixture(
      "axum-temporal",
      (_, project) => {
        const output = snapshot(join(project, "app/generated"));
        original ??= output;
        const changed = differences(original, output);
        deepStrictEqual(changed, changes);
        console.log("Changes from initial generation", changed);
      },
      {
        args: [String(limit), precision],
        cargoTarget: process.env.CARGO_TARGET_DIR ?? target,
        prepare(project) {
          cpSync(join(packs, "types/rust"), join(project, "packs/types"), {
            recursive: true,
          });
          cpSync(
            join(packs, "clients/rust-client-sdk"),
            join(project, "packs/client"),
            { recursive: true },
          );
          const source = join(project, "contracts/author.py");
          writeFileSync(
            source,
            readFileSync(source, "utf8")
              .replace("default=50", `default=${limit}`)
              .replace('"millisecond"', `"${precision}"`),
          );
        },
      },
    );
  }
} finally {
  rmSync(target, { recursive: true, force: true });
}
