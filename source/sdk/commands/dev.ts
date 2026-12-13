#!/usr/bin/env bun
/**
 * Local development loop for the public Dryv repository: the Engine API with its four template servers,
 * restarted when engine, API or template-server code changes, and the TypeScript author and compiler
 * rebuilt when their sources change. It needs nothing outside this repository. (`--engine-only` is
 * accepted for backwards compatibility and does nothing: there is nothing else to start.)
 *
 * The Platform's own services are started from the Platform repository.
 */
import { type FSWatcher, watch } from "node:fs";
import { join, resolve } from "node:path";
import { type Subprocess, spawn } from "bun";

const root = resolve(import.meta.dir, "../../..");
const supportsColor =
  process.env.FORCE_COLOR !== undefined ||
  (process.env.NO_COLOR === undefined && process.stdout.isTTY === true);
const serviceColors = ["\u001b[36m", "\u001b[35m", "\u001b[33m"] as const;
type Service = {
  name: string;
  cwd: string;
  args: string[];
  url?: string;
  env?: Record<string, string>;
};

export function configuredEnginePort(
  parent: NodeJS.ProcessEnv = process.env,
): number {
  const rawPort = parent.DRYV_ENGINE_PORT?.trim() || "8750";
  const port = Number(rawPort);
  if (!Number.isInteger(port) || port < 1 || port > 65_535) {
    throw new Error("DRYV_ENGINE_PORT must be an integer from 1 to 65535");
  }
  return port;
}

const enginePort = configuredEnginePort();
const services: Service[] = [
  {
    name: "api",
    cwd: root,
    args: [
      "uv",
      "run",
      "--project",
      "source/engine/python/api",
      "dryv-api",
      "serve",
      "--host",
      "127.0.0.1",
      "--port",
      String(enginePort),
      "--template-server",
      "source/engine/python/api/dryv.server.yaml",
    ],
    url: `http://127.0.0.1:${enginePort}/`,
  },
];
function serviceByName(name: string): Service {
  const service = services.find((candidate) => candidate.name === name);
  if (!service)
    throw new Error(`development service is not configured: ${name}`);
  return service;
}

function serviceUrl(service: Service): string {
  if (!service.url) throw new Error(`[${service.name}] has no readiness URL`);
  return service.url;
}

const children = new Map<string, { child: Subprocess; service: Service }>();
const watchers: FSWatcher[] = [];
let stopping = false;
let usingExternalApi = false;

const restartDirectories = [
  "source/engine/python/engine/src",
  "source/engine/python/api/src",
  "source/plugins/templating/jinja/src",
  "source/plugins/templating/handlebars/src",
  "source/plugins/templating/mustache/src",
  "source/plugins/templating/liquid/src",
].map((path) => join(root, path));
const buildTargets = [
  join(root, "source/plugins/authoring/typescript/author"),
  join(root, "source/plugins/authoring/typescript/compiler"),
];
const relevantSource = /\.(py|ts|tsx|yaml|yml|json)$/;
const ignoredSource =
  /(__pycache__|node_modules|\/dist\/|\.venv|\.pytest_cache|\.mypy_cache)/;

export function hasExpectedRenderers(value: unknown): boolean {
  if (
    typeof value !== "object" ||
    value === null ||
    !("template_servers" in value)
  )
    return false;
  const servers = (value as { template_servers?: unknown }).template_servers;
  if (!Array.isArray(servers)) return false;
  const names = new Set(
    servers.flatMap((entry) =>
      typeof entry === "object" &&
      entry !== null &&
      "name" in entry &&
      typeof entry.name === "string"
        ? [entry.name]
        : [],
    ),
  );
  return ["jinja", "handlebars", "mustache", "liquid"].every((name) =>
    names.has(name),
  );
}

function paintServicePrefix(name: string, color: string): string {
  const prefix = `[${name}]`;
  return supportsColor ? `${color}${prefix}\u001b[0m` : prefix;
}

async function stream(
  stream: ReadableStream<Uint8Array>,
  name: string,
  color: string,
  isError: boolean,
): Promise<void> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  while (true) {
    const { value, done } = await reader.read();
    pending += value ? decoder.decode(value, { stream: !done }) : "";
    const lines = pending.split(/\r?\n/);
    pending = lines.pop() ?? "";
    for (const line of lines)
      if (line)
        (isError ? process.stderr : process.stdout).write(
          `${paintServicePrefix(name, color)} ${line}\n`,
        );
    if (done) break;
  }
  if (pending)
    (isError ? process.stderr : process.stdout).write(
      `${paintServicePrefix(name, color)} ${pending}\n`,
    );
}

export function childColorEnvironment(
  parent: NodeJS.ProcessEnv = process.env,
): NodeJS.ProcessEnv {
  const useColor =
    parent.FORCE_COLOR !== undefined ||
    (parent.NO_COLOR === undefined && process.stdout.isTTY === true);
  return {
    ...parent,
    ...(useColor
      ? { FORCE_COLOR: parent.FORCE_COLOR ?? "1", NO_COLOR: undefined }
      : { NO_COLOR: parent.NO_COLOR ?? "1", FORCE_COLOR: undefined }),
  };
}

function start(service: Service): void {
  console.log(`\n[${service.name}] starting: ${service.args.join(" ")}`);
  const child = spawn(service.args, {
    cwd: service.cwd,
    stdout: "pipe",
    stderr: "pipe",
    env: { ...childColorEnvironment(), ...service.env },
    detached: true,
  });
  children.set(service.name, { child, service });
  const colorIndex =
    services.findIndex(({ name }) => name === service.name) %
    serviceColors.length;
  const color = serviceColors[colorIndex] ?? "\u001b[36m";
  void stream(child.stdout, service.name, color, false);
  void stream(child.stderr, service.name, color, true);
  void child.exited.then((code) => {
    if (stopping || children.get(service.name)?.child !== child) return;
    console.error(`[${service.name}] exited with code ${code}`);
    void stopAll(1);
  });
}

async function stopService(name: string, signalGroup = true): Promise<void> {
  const record = children.get(name);
  if (!record) return;
  children.delete(name);
  const { child } = record;
  if (signalGroup) {
    try {
      process.kill(-child.pid, "SIGTERM");
    } catch {
      /* already exited */
    }
  } else {
    child.kill("SIGTERM");
  }
  const exited = await Promise.race([
    child.exited.then(() => true),
    Bun.sleep(5000).then(() => false),
  ]);
  if (!exited) {
    try {
      process.kill(-child.pid, "SIGKILL");
    } catch {
      /* already exited */
    }
    await child.exited;
  }
}

function debounce(
  action: () => void | Promise<void>,
  delayMs = 300,
): () => void {
  let timer: ReturnType<typeof setTimeout> | null = null;
  return () => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      if (!stopping) void action();
    }, delayMs);
  };
}

async function waitApiReady(): Promise<void> {
  const service = serviceByName("api");
  for (let attempt = 0; attempt < 120; attempt++) {
    if (stopping) return;
    if (!children.has("api"))
      throw new Error(
        `[api] stopped before becoming ready; check for port ${enginePort} conflicts`,
      );
    try {
      const response = await fetch(serviceUrl(service));
      if (response.ok && hasExpectedRenderers(await response.json())) {
        console.log(
          `[api] ready with Jinja, Handlebars, Mustache, and Liquid connected at ${service.url}`,
        );
        return;
      }
    } catch {
      /* retry until API and manifest renderers connect */
    }
    await Bun.sleep(500);
  }
  throw new Error(
    `[api] did not discover all four renderers; check port ${enginePort} and the renderer errors above`,
  );
}

async function isApiAlreadyReady(): Promise<boolean> {
  try {
    const response = await fetch(serviceUrl(serviceByName("api")));
    return response.ok && hasExpectedRenderers(await response.json());
  } catch {
    return false;
  }
}

function watchSources(): void {
  const restartApi = debounce(async () => {
    if (usingExternalApi) {
      console.log(
        "[dev] using an existing Engine API; source changes will not restart that process",
      );
      return;
    }
    console.log(
      "[dev] source change detected; restarting the API and manifest renderers",
    );
    await stopService("api");
    if (stopping) return;
    start(serviceByName("api"));
    try {
      await waitApiReady();
    } catch (error) {
      console.error(error);
      await stopAll(1);
    }
  });

  for (const directory of restartDirectories) {
    try {
      watchers.push(
        watch(directory, { recursive: true }, (_event, filename) => {
          const path = filename?.toString() ?? "";
          if (relevantSource.test(path) && !ignoredSource.test(path))
            restartApi();
        }),
      );
    } catch (error) {
      console.error(
        `[dev] cannot watch ${directory}: ${error instanceof Error ? error.message : String(error)}`,
      );
    }
  }

  for (const directory of [join(root, "source/engine/python/api")]) {
    try {
      watchers.push(
        watch(directory, { recursive: true }, (_event, filename) => {
          const path = filename?.toString() ?? "";
          if (
            (path === "dryv.server.yaml" || relevantSource.test(path)) &&
            !ignoredSource.test(path)
          )
            restartApi();
        }),
      );
    } catch (error) {
      console.error(
        `[dev] cannot watch ${directory}: ${error instanceof Error ? error.message : String(error)}`,
      );
    }
  }

  for (const directory of buildTargets) {
    let building = false;
    let queued = false;
    let scheduleBuild: () => void;
    const rebuild = async () => {
      if (building) {
        queued = true;
        return;
      }
      building = true;
      console.log(`[dev] rebuilding ${directory.slice(root.length + 1)}`);
      const result = Bun.spawnSync(["bun", "run", "build"], {
        cwd: directory,
        stdout: "inherit",
        stderr: "inherit",
      });
      console.log(
        result.exitCode === 0
          ? `[dev] build passed: ${directory.slice(root.length + 1)}`
          : `[dev] build failed: ${directory.slice(root.length + 1)}`,
      );
      building = false;
      if (queued && !stopping) {
        queued = false;
        scheduleBuild();
      }
    };
    scheduleBuild = debounce(rebuild);
    for (const subdirectory of ["src", "bin"]) {
      try {
        watchers.push(
          watch(
            join(directory, subdirectory),
            { recursive: true },
            (_event, filename) => {
              if (filename?.toString().endsWith(".ts")) scheduleBuild();
            },
          ),
        );
      } catch {
        /* packages may not have a bin directory */
      }
    }
  }
}

async function stopAll(exitCode = 0): Promise<void> {
  if (stopping) return;
  stopping = true;
  for (const watcher of watchers) watcher.close();
  await stopService("api", false);
  for (const name of [...children.keys()]) await stopService(name);
  if (exitCode !== 0) process.exitCode = exitCode;
}

export async function main(): Promise<void> {
  for (const signal of ["SIGINT", "SIGTERM"] as const)
    process.once(signal, () => void stopAll());
  try {
    watchSources();
    if (await isApiAlreadyReady()) {
      usingExternalApi = true;
      console.log(
        "[api] using the existing Engine API with Jinja, Handlebars, Mustache, and Liquid",
      );
    } else {
      start(serviceByName("api"));
      await waitApiReady();
    }
    console.log(
      `\nDryv Engine dev services are ready. Press Ctrl-C to stop all supervised processes.`,
    );
    await Promise.all([...children.values()].map(({ child }) => child.exited));
  } catch (error) {
    console.error(error);
    await stopAll(1);
  }
}

if (import.meta.main) await main();
