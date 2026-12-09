#!/usr/bin/env bun
/** Check the two curated projects; --verify-generated also renders twice in isolation. */
import { createHash } from "node:crypto";
import { mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "./cli.ts";

const ROOT = resolve(import.meta.dir, "../..");
const PROJECTS = join(ROOT, "examples/projects");
const API_URL = process.env.DRYV_API_URL ?? "http://127.0.0.1:8750";
const PYTHON = join(
  ROOT,
  "source/plugins/authoring/python/compiler/.venv/bin/python",
);

function run(command: string[], cwd = ROOT): void {
  const result = Bun.spawnSync(command, {
    cwd,
    stdout: "inherit",
    stderr: "inherit",
  });
  if (result.exitCode !== 0)
    throw new Error(`${command.join(" ")} failed (${result.exitCode})`);
}

function generatedDigest(directory: string): string {
  const hash = createHash("sha256");
  function visit(path: string): void {
    for (const entry of readdirSync(path, { withFileTypes: true }).sort(
      (a, b) => a.name.localeCompare(b.name),
    )) {
      const file = join(path, entry.name);
      if (entry.isDirectory()) visit(file);
      else hash.update(file.slice(directory.length)).update(readFileSync(file));
    }
  }
  visit(directory);
  return hash.digest("hex");
}

async function apiReachable(): Promise<boolean> {
  try {
    return (await fetch(`${API_URL}/`)).ok;
  } catch {
    return false;
  }
}

async function ensureApi(): Promise<(() => void) | null> {
  if (await apiReachable()) return null;
  if (process.env.DRYV_API_URL !== undefined) {
    throw new Error(
      `Configured API is unavailable at ${API_URL}; refusing to start a different server`,
    );
  }
  const server = Bun.spawn(
    [
      "uv",
      "run",
      "dryv-api",
      "serve",
      "--port",
      new URL(API_URL).port || "8750",
    ],
    {
      cwd: join(ROOT, "source", "engine", "python", "api"),
      stdout: "ignore",
      stderr: "ignore",
    },
  );
  for (let attempt = 0; attempt < 120; attempt += 1) {
    if (await apiReachable()) return () => server.kill();
    await Bun.sleep(500);
  }
  server.kill();
  throw new Error(`Dryv API did not start at ${API_URL}`);
}

async function main(): Promise<void> {
  run(["bun", "test", "scripts/examples.test.ts"]);
  const args = process.argv.slice(2);
  const verify = args.includes("--verify-generated");
  const named = args.filter((name) => !name.startsWith("--"));
  const projects = named.length ? named : readdirSync(PROJECTS).sort();
  const stop = verify ? await ensureApi() : null;
  try {
    for (const name of projects) {
      if (!["quickstart", "coordinated"].includes(name))
        throw new Error(`Unknown example: ${name}`);
      const source = join(PROJECTS, name);
      run(
        [
          PYTHON,
          "-m",
          "mypy",
          "--strict",
          "--follow-imports=silent",
          "contracts",
        ],
        source,
      );
      run([
        join(ROOT, "node_modules/.bin/pyright"),
        "--pythonpath",
        PYTHON,
        "--project",
        source,
      ]);
      const parent = mkdtempSync(join(tmpdir(), "dryv-example-"));
      const prepared = join(parent, "project");
      try {
        run(["python3", join(source, "prepare.py"), prepared]);
        if (verify) {
          run(["git", "init", "--quiet"], prepared);
          run(["git", "add", "-A"], prepared);
          run(
            [...cliCommand(), "trust", "--root", prepared, "--yes"],
            prepared,
          );
          const generate = [
            ...cliCommand(),
            "generate",
            "--root",
            prepared,
            "--yes",
            "--api",
            API_URL,
          ];
          run(generate, prepared);
          const first = generatedDigest(join(prepared, "generated"));
          run(generate, prepared);
          if (first !== generatedDigest(join(prepared, "generated")))
            throw new Error(`${name}: generation differs on repeat`);
        }
        console.log(
          `✓ ${name}: authored, compiled${verify ? ", generated deterministically" : ""}`,
        );
      } finally {
        rmSync(parent, { recursive: true, force: true });
      }
    }
  } finally {
    stop?.();
  }
}
await main();
