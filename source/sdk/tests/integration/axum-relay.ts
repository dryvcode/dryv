#!/usr/bin/env bun
/** Generate the gateway and provider and exercise typed forwarding and direct HTTP denial.
 * Run with bun source/sdk/tests/integration/axum-relay.ts from a prepared checkout.
 */
import { strict as assert } from "node:assert";
import { readFileSync, cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const root = resolve(import.meta.dir, "../../../..");
const work = mkdtempSync(join(tmpdir(), "dryv-axum-relay-"));
const project = join(work, "project");

function run(cmd: string[], cwd: string): void {
  const result = Bun.spawnSync(cmd, {
    cwd,
    env: { ...process.env, XDG_STATE_HOME: join(work, "state") },
    stdout: "inherit",
    stderr: "inherit",
  });
  if (result.exitCode) throw new Error(`${cmd[0]} failed (${result.exitCode})`);
}

try {
  cpSync(join(root, "source/sdk/tests/fixtures/projects/axum-relay"), project, {
    recursive: true,
  });
  cpSync(
    join(root, "packs/unit/backend/axum-backend"),
    join(project, "packs/axum"),
    { recursive: true },
  );
  const cli = cliCommand();
  run([...cli, "trust", "--root", project, "--yes"], root);
  run([...cli, "generate", "--yes"], project);
  const generated = join(project, "generated/src");
  const relay = readFileSync(join(generated, "relay/mod.rs"), "utf8");
  assert.match(relay, /pub async fn worker_submit\(/);
  assert.doesNotMatch(relay, /worker_private|worker\.Private|\/private/);
  const gateway = readFileSync(join(generated, "lib.rs"), "utf8");
  assert.match(gateway, /pub mod routers\s*\{\s*\}/);
  assert.doesNotMatch(gateway, /pub mod jobs|worker_jobs|worker::jobs/);
  const provider = readFileSync(join(project, "provider/src/lib.rs"), "utf8");
  assert.match(provider, /pub use crate::worker::jobs::\*/);
  run(["cargo", "test", "--quiet"], join(project, "app"));
} finally {
  rmSync(work, { recursive: true, force: true });
}
