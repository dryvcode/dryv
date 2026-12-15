#!/usr/bin/env bun
/** Generate a durable workflow and exercise admission, restart and compensation.
 * Run with bun source/sdk/tests/integration/axum-workflow.ts from a prepared checkout.
 */
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const root = resolve(import.meta.dir, "../../../..");
const work = mkdtempSync(join(tmpdir(), "dryv-axum-workflow-"));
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
  cpSync(
    join(root, "source/sdk/tests/fixtures/projects/axum-workflow"),
    project,
    {
      recursive: true,
    },
  );
  cpSync(
    join(root, "packs/unit/backend/axum-backend"),
    join(project, "packs/axum"),
    { recursive: true },
  );
  const cli = cliCommand();
  run([...cli, "trust", "--root", project, "--yes"], root);
  run([...cli, "generate", "--yes"], project);
  run(["cargo", "run", "--quiet"], join(project, "app"));
} finally {
  rmSync(work, { recursive: true, force: true });
}
