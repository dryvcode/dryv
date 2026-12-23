#!/usr/bin/env bun
/** Dispatch success and bodyless redirect outcomes over loopback.
 * Run with bun source/sdk/tests/integration/axum-outcomes.ts from a prepared checkout.
 */
import {
  cpSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const root = resolve(import.meta.dir, "../../../..");
const work = mkdtempSync(join(tmpdir(), "dryv-axum-outcomes-"));
const project = join(work, "project");

function run(cmd: string[], cwd: string, rejection?: string): void {
  const result = Bun.spawnSync(cmd, {
    cwd,
    env: {
      ...process.env,
      PATH: [
        join(root, "source/plugins/authoring/python/compiler/.venv/bin"),
        process.env.PATH,
      ].join(delimiter),
      XDG_STATE_HOME: join(work, "state"),
    },
    stdout: rejection ? "pipe" : "inherit",
    stderr: rejection ? "pipe" : "inherit",
  });
  if (rejection) {
    const report = String(result.stdout) + String(result.stderr);
    if (!result.exitCode || !report.includes(rejection))
      throw new Error(`Expected ${rejection} but received ${report}`);
    console.log("Rejected before generation", rejection);
    return;
  }
  if (result.exitCode) throw new Error(`${cmd[0]} failed (${result.exitCode})`);
}

try {
  cpSync(
    join(root, "source/sdk/tests/fixtures/projects/axum-outcomes"),
    project,
    {
      recursive: true,
    },
  );
  for (const [name, pack] of Object.entries({
    axum: "backend/axum-backend",
    rpc_client: "clients/rust-jsonrpc-client",
    rpc_server: "backend/rust-jsonrpc-server",
    client: "clients/rust-client-sdk",
    types: "types/rust",
    web: "clients/ts-api-client",
  })) {
    cpSync(join(root, "packs/unit", pack), join(project, "packs", name), {
      recursive: true,
    });
  }
  cpSync(
    join(root, "source/runtime/jsonrpc/rust"),
    join(project, "app/runtime"),
    { recursive: true, filter: (path) => !path.endsWith("/target") },
  );
  const cli = cliCommand();
  const manifest = join(project, "dryv.yaml");
  const original = readFileSync(manifest, "utf8");
  for (const [before, after, code] of [
    ["http: true", "http: false", "http.types.mismatch"],
    [
      "types_crate: answer_types",
      "types_crate: unrelated",
      "http.types.mismatch",
    ],
    ["types_crate: answer_types", 'types_crate: ""', "http.types.missing"],
  ] as const) {
    writeFileSync(manifest, original.replace(before, after));
    run([...cli, "trust", "--root", project, "--yes"], root);
    run([...cli, "generate", "--check", "--yes"], project, code);
  }
  writeFileSync(manifest, original);
  run([...cli, "trust", "--root", project, "--yes"], root);
  run([...cli, "generate", "--yes"], project);
  run([...cli, "generate", "--check"], project);
  run(
    [join(root, "node_modules/.bin/tsc"), "--noEmit"],
    join(project, "app/generated/web"),
  );
  run(["cargo", "test", "--quiet"], join(project, "app"));
} finally {
  rmSync(work, { recursive: true, force: true });
}
