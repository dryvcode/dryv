import { type ChildProcess, spawn } from "node:child_process";
import {
  closeSync,
  existsSync,
  mkdtempSync,
  openSync,
  readFileSync,
  rmSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { LOCAL_API_URL } from "#root/src/cli/defaults.js";
import { sleep } from "#root/src/platform/process.js";
import { describeProbe, probeEngine } from "./probe.ts";

const START_ATTEMPTS = 120;
const START_INTERVAL_MS = 500;
/**
 * Largest WebSocket message, in MiB, the temporary local Engine accepts (DRYV_API_MAX_REQUEST_SIZE_MB).
 * The Engine default is 64 MiB. A large project sends its previous generation evidence back with the
 * next request (about 82 MB for a project of about 4,300 files), which the default rejects with code
 * 1009. This Engine serves one local user, so the limit is generous. A value already set in the
 * environment wins.
 */
export const LOCAL_MAX_REQUEST_SIZE_MB = "1024";

/** The environment the temporary Engine starts with: the caller's, plus the request size limit. */
export function throwawayEngineEnvironment(
  base: NodeJS.ProcessEnv,
): NodeJS.ProcessEnv {
  return {
    ...base,
    DRYV_API_MAX_REQUEST_SIZE_MB:
      base.DRYV_API_MAX_REQUEST_SIZE_MB ?? LOCAL_MAX_REQUEST_SIZE_MB,
  };
}

let running: ChildProcess | null = null;
let runningExit: Promise<number> | null = null;
let logDirectory: string | null = null;
const LOG_TAIL_BYTES = 2000;

/** The last part of what the temporary Engine wrote, from its log file (bounded). */
function engineLogTail(): string {
  if (logDirectory === null) return "";
  try {
    const text = readFileSync(path.join(logDirectory, "engine.log"), "utf8");
    return text.slice(-LOG_TAIL_BYTES).trim();
  } catch {
    return "";
  }
}

/** The Engine package of this repository, found from this file (source/cli/src/engine). */
export function engineProjectDirectory(): string {
  let directory = path.dirname(fileURLToPath(import.meta.url));
  while (true) {
    const candidate = path.join(directory, "source/engine/python/api");
    if (existsSync(path.join(candidate, "pyproject.toml"))) return candidate;
    const parent = path.dirname(directory);
    if (parent === directory)
      throw new Error("Cannot locate Engine checkout from the starter CLI");
    directory = parent;
  }
}

/**
 * Make sure an Engine answers at `url`. Only the default local URL, and only when the caller named no
 * Engine themselves (`explicit`), may get a throwaway Engine started here; it stops with `stopThrowawayEngine`.
 * A caller-provided URL is never replaced.
 */
export interface EnsureEngineOptions {
  /** How long to wait for a busy Engine to answer; default `DRYV_ENGINE_WAIT_SECONDS` or 300 s. */
  readonly waitMs?: number;
}

function defaultWaitMs(): number {
  const seconds = Number(process.env.DRYV_ENGINE_WAIT_SECONDS);
  return Number.isFinite(seconds) && seconds > 0 ? seconds * 1000 : 300_000;
}

export async function ensureEngine(
  url: string,
  explicit: boolean,
  options: EnsureEngineOptions = {},
): Promise<void> {
  let probe = await probeEngine(url);
  if (probe.state === "engine") return;
  if (probe.state === "other")
    throw new Error(
      `${describeProbe(url, probe)}. Stop that server, or pass --api / set DRYV_API_URL to a Dryv Engine.`,
    );
  if (probe.state === "busy") {
    // Something is listening: never start a second Engine. Wait, bounded, for it to answer.
    const deadline = Date.now() + (options.waitMs ?? defaultWaitMs());
    while (probe.state === "busy" && Date.now() < deadline)
      probe = await probeEngine(url);
    if (probe.state === "engine") return;
    if (probe.state === "busy")
      throw new Error(
        `An Engine may be listening at ${url} but it is busy: ${describeProbe(url, probe)} (it may be running another plan). Try again later, raise DRYV_ENGINE_WAIT_SECONDS, or use --api to a different Engine.`,
      );
    if (probe.state === "other")
      throw new Error(
        `${describeProbe(url, probe)}. Stop that server, or pass --api / set DRYV_API_URL to a Dryv Engine.`,
      );
  }
  if (explicit || url !== LOCAL_API_URL)
    throw new Error(
      `${describeProbe(url, probe)}. This URL was set by you, so no local Engine is started for it; start an Engine there (bun run dev:engine) or change --api / DRYV_API_URL.`,
    );
  await startThrowawayEngine(url);
}

async function startThrowawayEngine(url: string): Promise<void> {
  const cwd = engineProjectDirectory();
  if (!existsSync(cwd))
    throw new Error(
      `No Engine answers at ${url} and the Engine source was not found at ${cwd}. Start one with \`bun run dev:engine\`.`,
    );
  const port = new URL(url).port;
  console.error(`No Dryv Engine at ${url}; starting a temporary local one…`);
  logDirectory = mkdtempSync(path.join(os.tmpdir(), "dryv-engine-"));
  const setupRoot = path.resolve(cwd, "../../../..");
  const runtimeFile = path.join(setupRoot, ".dryv/runtime.json");
  let configuredPython: string | undefined;
  let templateServer: string | undefined;
  if (existsSync(runtimeFile)) {
    const settings: unknown = JSON.parse(readFileSync(runtimeFile, "utf8"));
    if (
      typeof settings !== "object" ||
      settings === null ||
      !("python" in settings) ||
      typeof settings.python !== "string" ||
      !("templateServer" in settings) ||
      typeof settings.templateServer !== "string"
    )
      throw new Error(
        `Invalid local runtime setup: ${runtimeFile}; rerun setup`,
      );
    configuredPython = settings.python;
    templateServer = settings.templateServer;
  }
  const python = process.env.DRYV_ENGINE_PYTHON ?? configuredPython;
  const executable =
    python === undefined
      ? "uv"
      : path.join(
          path.dirname(python),
          process.platform === "win32" ? "dryv-api.exe" : "dryv-api",
        );
  const args = python === undefined ? ["run", "dryv-api", "serve"] : ["serve"];
  args.push("--host", "127.0.0.1", "--port", port);
  if (templateServer) args.push("--template-server", templateServer);
  const log = openSync(path.join(logDirectory, "engine.log"), "w");
  const child = spawn(executable, args, {
    cwd,
    stdio: ["ignore", log, log],
    env: throwawayEngineEnvironment(process.env),
  });
  closeSync(log);
  running = child;
  runningExit = new Promise<number>((resolveExit) => {
    child.once("error", () => resolveExit(127));
    child.once("exit", (code) => resolveExit(code ?? 1));
  });
  process.once("exit", () => child.kill());
  let portTaken = false;
  for (let attempt = 0; attempt < START_ATTEMPTS; attempt += 1) {
    if (child.exitCode !== null || child.pid === undefined) {
      // Our Engine exited: if something else answers on the port, it was taken.
      portTaken = (await probeEngine(url)).state !== "down";
      break;
    }
    const probe = await probeEngine(url);
    if (probe.state === "engine") return;
    if (probe.state === "other") {
      portTaken = true;
      break;
    }
    await sleep(START_INTERVAL_MS);
  }
  running?.kill();
  await runningExit;
  const tail = engineLogTail();
  await stopThrowawayEngine();
  throw new Error(
    `${portTaken ? `The temporary Engine could not start because port ${port} is already in use by another process. Stop it, or use --api to another Engine. ` : ""}The temporary Engine did not start at ${url}. Run setup for your runtime (see the starter CLI README), or start an Engine yourself.${tail === "" ? "" : `\nEngine output (last ${LOG_TAIL_BYTES} bytes):\n${tail}`}`,
  );
}

function cleanLog(): void {
  if (logDirectory !== null)
    rmSync(logDirectory, { recursive: true, force: true });
  logDirectory = null;
}

export async function stopThrowawayEngine(): Promise<void> {
  const child = running;
  running = null;
  if (child !== null) {
    child.kill();
    await runningExit;
    runningExit = null;
  }
  cleanLog();
}
