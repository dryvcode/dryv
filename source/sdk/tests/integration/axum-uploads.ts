#!/usr/bin/env bun
/** Generate the five hosted packs and send Rust and TypeScript uploads through Axum on loopback.
 * Run with bun source/sdk/tests/integration/axum-uploads.ts from a prepared checkout.
 */
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const root = resolve(import.meta.dir, "../../../..");
const work = mkdtempSync(join(tmpdir(), "dryv-axum-uploads-"));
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
    join(root, "source/sdk/tests/fixtures/projects/axum-uploads"),
    project,
    {
      recursive: true,
    },
  );
  for (const pack of [
    "backend/axum-backend",
    "clients/rust-client-sdk",
    "clients/ts-api-client",
    "clients/kotlin-client-sdk",
    "clients/swift-client-sdk",
  ]) {
    cpSync(
      join(root, "packs/unit", pack),
      join(project, "packs", pack.split("/")[1]!),
      {
        recursive: true,
      },
    );
  }
  const cli = cliCommand();
  run([...cli, "trust", "--root", project, "--yes"], root);
  run([...cli, "generate", "--yes"], project);
  for (const [client, extension] of [
    ["kotlin", "kt"],
    ["swift", "swift"],
  ] as const) {
    const sources = new Bun.Glob(`**/*.${extension}`);
    let found = false;
    for (const file of sources.scanSync({ cwd: join(project, client) })) {
      const source = await Bun.file(join(project, client, file)).text();
      if (
        source.includes("/v1/files/uploads") &&
        source.includes('"If-Match"')
      ) {
        found = true;
        break;
      }
    }
    if (!found)
      throw new Error(`${client} lost the scoped path or precondition`);
  }
  cpSync(join(project, "app/client.ts"), join(project, "typescript/client.ts"));
  run(["cargo", "test", "--quiet"], join(project, "app"));
} finally {
  rmSync(work, { recursive: true, force: true });
}
