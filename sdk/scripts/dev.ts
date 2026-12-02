#!/usr/bin/env bun
/**
 * Local development loop for working on Dryv and a project that uses it at the same time.
 *
 *   bun sdk/scripts/dev.ts                # engine API on http://127.0.0.1:8750
 *   bun sdk/scripts/dev.ts --port 8751
 *
 * - Runs the engine API from source and restarts it when engine, API or template-server code
 *   changes (Python, TypeScript, server descriptors).
 * - Rebuilds the TypeScript author and compiler when their sources change, so a project linked
 *   to them (file: dependencies) picks up the change on its next compile.
 *
 * Projects drive a `dryv` CLI (not in this repository) against it: `dryv … --api http://127.0.0.1:8750`.
 */
import { watch } from "node:fs";
import { join, resolve } from "node:path";
import type { Subprocess } from "bun";

const REPO = resolve(import.meta.dir, "..");
const API = join(REPO, "source", "engine", "python", "api");
const args = process.argv.slice(2);
const port = args.includes("--port")
  ? (args[args.indexOf("--port") + 1] ?? "8750")
  : "8750";

const RESTART_ON = [
  join(REPO, "source", "engine", "python", "engine", "src"),
  join(REPO, "source", "engine", "python", "api", "src"),
  join(REPO, "source", "engine", "python", "api", "servers"),
  join(REPO, "source", "plugins", "templating", "jinja", "src"),
  join(REPO, "source", "plugins", "templating", "handlebars", "src"),
];
const BUILD_ON: ReadonlyArray<{ name: string; dir: string }> = [
  {
    name: "author",
    dir: join(REPO, "source", "plugins", "authoring", "typescript", "author"),
  },
  {
    name: "compiler",
    dir: join(REPO, "source", "plugins", "authoring", "typescript", "compiler"),
  },
];
const RELEVANT = /\.(py|ts|tsx|yaml|yml|json)$/;
const IGNORED =
  /(__pycache__|node_modules|\/dist\/|\.venv|\.pytest_cache|\.mypy_cache)/;

const log = (message: string) =>
  console.log(
    `\x1b[2m[dev ${new Date().toLocaleTimeString()}]\x1b[0m ${message}`,
  );

let api: Subprocess | null = null;

function startApi() {
  log(`engine API → http://127.0.0.1:${port}`);
  // detached: the API launches template servers as children; kill the whole group on restart.
  api = Bun.spawn(["uv", "run", "dryv-api", "serve", "--port", port], {
    cwd: API,
    stdout: "inherit",
    stderr: "inherit",
    detached: true,
  });
  const started = api;
  // An unexpected exit (crash, port in use) retries after a pause; stopApi() clears `api` first.
  void started.exited.then((code) => {
    if (api !== started) return;
    api = null;
    log(`engine API exited (code ${code}); retrying in 3s`);
    setTimeout(() => {
      if (api === null) startApi();
    }, 3000);
  });
}

async function stopApi() {
  if (api === null) return;
  const process_ = api;
  api = null;
  try {
    process.kill(-process_.pid, "SIGTERM");
  } catch {
    process_.kill();
  }
  const exited = await Promise.race([
    process_.exited.then(() => true),
    Bun.sleep(5000).then(() => false),
  ]);
  if (!exited) {
    try {
      process.kill(-process_.pid, "SIGKILL");
    } catch {
      process_.kill("SIGKILL");
    }
    await process_.exited;
  }
}

function debounce(action: () => void | Promise<void>, ms = 300) {
  let timer: ReturnType<typeof setTimeout> | null = null;
  return () => {
    if (timer !== null) clearTimeout(timer);
    timer = setTimeout(() => void action(), ms);
  };
}

// Restarts run one at a time so a second change never starts an API while the old one still holds the port.
let restarting: Promise<void> = Promise.resolve();
const restart = debounce(() => {
  restarting = restarting.then(async () => {
    log("change detected, restarting the engine API");
    await stopApi();
    startApi();
  });
});

for (const dir of RESTART_ON) {
  watch(dir, { recursive: true }, (_event, file) => {
    if (file && RELEVANT.test(file) && !IGNORED.test(file)) restart();
  });
}

const building = new Set<string>();
for (const target of BUILD_ON) {
  const rebuild = debounce(async () => {
    if (building.has(target.name)) return;
    building.add(target.name);
    log(`rebuilding the TypeScript ${target.name}`);
    const result = Bun.spawnSync(["bun", "run", "build"], {
      cwd: target.dir,
      stdout: "ignore",
      stderr: "inherit",
    });
    log(
      result.exitCode === 0
        ? `${target.name} rebuilt`
        : `${target.name} build failed`,
    );
    building.delete(target.name);
  });
  for (const sub of ["src", "bin"]) {
    try {
      watch(join(target.dir, sub), { recursive: true }, (_event, file) => {
        if (file && /\.ts$/.test(file)) rebuild();
      });
    } catch {
      // not every package has bin/
    }
  }
}

for (const signal of ["SIGINT", "SIGTERM"] as const) {
  process.on(signal, async () => {
    await stopApi();
    process.exit(0);
  });
}

startApi();
