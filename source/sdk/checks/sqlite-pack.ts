#!/usr/bin/env bun
/**
 * Generate the Rust types and SQLite storage packs with the real CLI. The crate must compile without
 * warnings and round trip rows; after a contract change the same database is upgraded with its data.
 *
 *   bun source/sdk/checks/sqlite-pack.ts          # --keep leaves the project for inspection
 */
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const ROOT = resolve(import.meta.dir, "../../..");
const FIXTURE = join(ROOT, "source/sdk/tests/fixtures/projects/sqlite-pack");
const cli = cliCommand();

const work = mkdtempSync(join(tmpdir(), "dryv-sqlite-pack-"));
const project = join(work, "project");
const app = join(project, "app");
cpSync(FIXTURE, project, { recursive: true });
cpSync(join(ROOT, "source/runtime/jsonrpc/rust"), join(project, "runtime"), {
  recursive: true,
  filter: (file) => !file.endsWith("/target"),
});
cpSync(join(ROOT, "packs"), join(project, "packs"), { recursive: true });
// Trust and CLI bookkeeping for the temporary project stay out of the user's own state.
const env = {
  ...process.env,
  XDG_STATE_HOME: join(work, "state"),
  FIXTURE_DB: join(work, "fixture.db"),
};

function run(cwd: string, args: string[]): boolean {
  return (
    Bun.spawnSync(args, { cwd, env, stdout: "inherit", stderr: "inherit" })
      .exitCode === 0
  );
}

function phase(name: "v1" | "v2"): boolean {
  cpSync(join(app, "phases", `${name}.rs`), join(app, "tests/database.rs"));
  return (
    run(project, [...cli, "generate", "--yes"]) &&
    run(project, [...cli, "generate", "--check"]) &&
    run(join(project, "generated/storage"), [
      "cargo",
      "clippy",
      "--",
      "-D",
      "warnings",
    ]) &&
    run(app, ["cargo", "test"])
  );
}

let passed =
  run(ROOT, [...cli, "trust", "--root", project, "--yes"]) && phase("v1");
if (passed) {
  cpSync(join(project, "dryv.ir.v2.yaml"), join(project, "dryv.ir.yaml"));
  passed = phase("v2");
}

if (!passed || process.argv.includes("--keep"))
  console.log(`Project kept at ${work}`);
else rmSync(work, { recursive: true, force: true });
process.exit(passed ? 0 : 1);
