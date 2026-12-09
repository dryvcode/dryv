#!/usr/bin/env bun
/**
 * Render a pack's test fixture through the real CLI and run its checks.
 *
 *   bun sdk/scripts/test-pack.ts <pack> [<pack> ...]
 *   bun sdk/scripts/test-pack.ts --all
 *   bun sdk/scripts/test-pack.ts --keep <pack>   # keep the rendered project to inspect it
 *
 * For each pack under examples/packs/<pack> with a tests/ folder:
 *   1. copy tests/fixture/ into a temporary project, with every example pack under packs/
 *      and the flagship IR as dryv.ir.yaml (unless the fixture brings its own);
 *   2. run `dryv generate --yes` against a Dryv API (started here if none is running);
 *   3. run tests/check.sh inside the project; a non-zero exit fails the pack.
 */
import { cpSync, existsSync, mkdtempSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand, skipWithoutCli } from "./cli.ts";

const REPO = resolve(import.meta.dir, "..");
const ROOT = resolve(REPO, "..");
const PACKS = join(ROOT, "examples", "packs");
const DEFAULT_API_URL = "http://127.0.0.1:8750";
const API_URL = process.env.DRYV_API_URL ?? DEFAULT_API_URL;

function packsWithTests(): string[] {
  return readdirSync(PACKS, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name)
    .sort();
}

async function apiResponse(): Promise<Response | null> {
  try {
    return await fetch(`${API_URL}/`);
  } catch {
    return null;
  }
}

async function ensureApi(): Promise<(() => Promise<void>) | null> {
  const response = await apiResponse();
  if (response?.ok) return null;
  if (response !== null) {
    throw new Error(
      `Dryv API responded with HTTP ${response.status} at ${API_URL}.`,
    );
  }
  if (process.env.DRYV_API_URL !== undefined) {
    throw new Error(
      `Configured Dryv API is unavailable at ${API_URL}; the pack runner will not start another server for a caller-configured URL.`,
    );
  }
  if (API_URL !== DEFAULT_API_URL) {
    throw new Error(`Dryv API is unavailable at ${API_URL}.`);
  }

  let server: ReturnType<typeof Bun.spawn> | undefined;
  let keepServer = false;
  try {
    // A throwaway local Engine: no database and no key.
    server = Bun.spawn(["uv", "run", "dryv-api", "serve", "--port", "8750"], {
      cwd: join(ROOT, "source", "engine", "python", "api"),
      stdout: "inherit",
      stderr: "inherit",
    });
    for (let attempt = 0; attempt < 120; attempt += 1) {
      const ready = await apiResponse();
      if (ready?.ok) {
        keepServer = true;
        return async () => {
          server?.kill();
          await server?.exited;
        };
      }
      if (ready !== null) {
        throw new Error(
          `The local Dryv API responded with HTTP ${ready.status}.`,
        );
      }
      await Bun.sleep(500);
    }
    throw new Error(`Dryv API did not start at ${API_URL}.`);
  } finally {
    if (!keepServer) {
      server?.kill();
      await server?.exited;
    }
  }
}

function run(command: string[], cwd: string): number {
  const result = Bun.spawnSync(command, {
    cwd,
    stdout: "inherit",
    stderr: "inherit",
  });
  return result.exitCode;
}

function prepare(pack: string): string {
  const project = mkdtempSync(join(tmpdir(), `dryv-pack-${pack}-`));
  cpSync(join(PACKS, pack, "tests", "fixture"), project, { recursive: true });
  for (const name of readdirSync(PACKS)) {
    const source = join(PACKS, name);
    if (!existsSync(join(source, "dryv.pack.yaml"))) continue;
    cpSync(source, join(project, "packs", name), {
      recursive: true,
      filter: (path) =>
        !path.startsWith(join(source, "tests")) &&
        path !== join(source, "dryv.yaml"),
    });
  }
  if (!existsSync(join(project, "dryv.ir.yaml"))) {
    cpSync(
      join(
        ROOT,
        "source/engine/python/engine/tests/fixtures/ir/flagship.ir.yaml",
      ),
      join(project, "dryv.ir.yaml"),
    );
  }
  // The CLI loads the workspace through git, so the project must be a repository.
  run(["git", "init", "-q"], project);
  run(["git", "add", "-A"], project);
  return project;
}

async function main(): Promise<number> {
  skipWithoutCli("pack fixture generation");
  const args = process.argv.slice(2);
  const keep = args.includes("--keep");
  const named = args.filter((arg) => !arg.startsWith("--"));
  const packs = args.includes("--all") ? packsWithTests() : named;
  if (packs.length === 0) {
    console.error(
      "usage: bun sdk/scripts/test-pack.ts <pack> [<pack> ...] | --all",
    );
    return 2;
  }
  const stopApi = await ensureApi();
  const failures: string[] = [];
  try {
    for (const pack of packs) {
      if (!packsWithTests().includes(pack))
        throw new Error(`Unknown curated pack: ${pack}`);
      if (pack === "postgresql") {
        for (const name of ["check", "partitioning"]) {
          const result = Bun.spawnSync(
            [
              "uv",
              "run",
              "--project",
              join(ROOT, "source/plugins/templating/jinja"),
              "python",
              join(PACKS, pack, "tests", `${name}.py`),
            ],
            {
              cwd: ROOT,
              env: {
                ...process.env,
                PYTHONPATH: join(ROOT, "source/engine/python/engine/src"),
              },
              stdout: "inherit",
              stderr: "inherit",
            },
          );
          if (result.exitCode !== 0) failures.push(`${pack}:${name}`);
        }
        continue;
      }
      const checks = join(PACKS, pack, "tests", "check.sh");
      if (!existsSync(checks)) {
        console.error(`✖ ${pack}: no tests/check.sh`);
        failures.push(pack);
        continue;
      }
      console.log(`\n▶ ${pack}`);
      const project = prepare(pack);
      const trusted = run(
        [...cliCommand(), "trust", "--root", project, "--yes"],
        ROOT,
      );
      const generated =
        trusted === 0
          ? run(
              [...cliCommand(), "generate", "--yes", "--api", API_URL],
              project,
            )
          : trusted;
      const checked =
        generated === 0 ? run(["bash", checks], project) : generated;
      if (checked === 0) {
        console.log(`✓ ${pack}${keep ? ` (project kept at ${project})` : ""}`);
        if (!keep) rmSync(project, { recursive: true, force: true });
      } else {
        console.error(`✖ ${pack} (project kept at ${project})`);
        failures.push(pack);
      }
    }
  } finally {
    await stopApi?.();
  }
  if (failures.length > 0) {
    console.error(`\nFailed: ${failures.join(", ")}`);
    return 1;
  }
  console.log(`\nAll ${packs.length} pack(s) passed.`);
  return 0;
}

process.exit(await main());
