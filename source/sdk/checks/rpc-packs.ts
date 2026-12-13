#!/usr/bin/env bun
/**
 * Generate the Rust types, JSON-RPC server and client packs with the real CLI, then build the
 * result and have the client call the server.
 *
 *   bun source/sdk/checks/rpc-packs.ts          # --keep leaves the project for inspection
 */
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const ROOT = resolve(import.meta.dir, "../../..");
const FIXTURE = join(ROOT, "source/sdk/tests/fixtures/projects/rpc-packs");

const work = mkdtempSync(join(tmpdir(), "dryv-rpc-packs-"));
const project = join(work, "project");
cpSync(FIXTURE, project, { recursive: true });
cpSync(join(ROOT, "packs"), join(project, "packs"), { recursive: true });
cpSync(join(ROOT, "source/runtime/jsonrpc/rust"), join(project, "runtime"), {
  recursive: true,
  filter: (path) => !path.endsWith("/target"),
});
// Trust and CLI bookkeeping for the temporary project stay out of the user's own state.
const env = { ...process.env, XDG_STATE_HOME: join(work, "state") };
const cli = cliCommand();

const steps: [cwd: string, args: string[]][] = [
  [ROOT, [...cli, "trust", "--root", project, "--yes"]],
  [project, [...cli, "generate", "--yes"]],
  [project, [...cli, "generate", "--check"]],
  [join(project, "app"), ["cargo", "test"]],
];

let failed = false;
for (const [cwd, args] of steps) {
  const { exitCode } = Bun.spawnSync(args, {
    cwd,
    env,
    stdout: "inherit",
    stderr: "inherit",
  });
  if (exitCode !== 0) {
    failed = true;
    break;
  }
}
if (failed || process.argv.includes("--keep"))
  console.log(`Project kept at ${project}`);
else rmSync(work, { recursive: true, force: true });
process.exit(failed ? 1 : 0);
