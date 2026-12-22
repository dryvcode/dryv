#!/usr/bin/env bun
import { randomBytes } from "node:crypto";
/** Generate the actual repository and exercise atomic replay and ownership on disposable Postgres.
 * Run with bun source/sdk/tests/integration/axum-replay.ts from a prepared checkout.
 */
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const root = resolve(import.meta.dir, "../../../..");
const work = mkdtempSync(join(tmpdir(), "dryv-axum-replay-"));
const project = join(work, "project");
const env = { ...process.env, XDG_STATE_HOME: join(work, "state") };
function run(
  cmd: string[],
  cwd: string = project,
  extra: Record<string, string> = {},
): string {
  const result = Bun.spawnSync(cmd, {
    cwd,
    env: { ...env, ...extra },
    stderr: "inherit",
  });
  if (result.exitCode) {
    console.error(result.stdout.toString());
    throw new Error(`${cmd[0]} failed (${result.exitCode})`);
  }
  return result.stdout.toString().trim();
}

let container: string | undefined;
try {
  cpSync(
    join(root, "source/sdk/tests/fixtures/projects/axum-replay"),
    project,
    { recursive: true },
  );
  cpSync(
    join(root, "packs/unit/backend/axum-backend"),
    join(project, "packs/axum"),
    { recursive: true },
  );
  cpSync(
    join(root, "packs/unit/clients/rust-client-sdk"),
    join(project, "packs/client"),
    { recursive: true },
  );
  const cli = cliCommand();
  run([...cli, "trust", "--root", project, "--yes"], root);
  run([...cli, "generate", "--yes"]);
  const app = join(project, "app");
  run(["cargo", "build", "--quiet"], app);
  const password = randomBytes(24).toString("hex");
  container = run(
    [
      "docker",
      "run",
      "--rm",
      "-d",
      "-p",
      "127.0.0.1::5432",
      "--tmpfs",
      "/var/lib/postgresql/data",
      "-e",
      "POSTGRES_PASSWORD",
      "postgres:17-alpine",
    ],
    project,
    { POSTGRES_PASSWORD: password },
  );
  const port = run(["docker", "port", container, "5432/tcp"]).split(":").at(-1);
  for (let i = 0; i < 60; i++) {
    if (
      Bun.spawnSync([
        "docker",
        "exec",
        container,
        "pg_isready",
        "-h",
        "127.0.0.1",
        "-U",
        "postgres",
      ]).exitCode === 0
    )
      break;
    if (i === 59) throw new Error("Postgres did not start");
    await Bun.sleep(500);
  }
  console.log(
    run(["cargo", "run", "--quiet"], app, {
      DATABASE_URL: `postgres://postgres:${password}@127.0.0.1:${port}/postgres`,
    }),
  );
} finally {
  if (container)
    Bun.spawnSync(["docker", "rm", "-f", container], { stderr: "inherit" });
  rmSync(work, { recursive: true, force: true });
}
