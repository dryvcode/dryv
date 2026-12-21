#!/usr/bin/env bun
/**
 * Install, generate, run, test, check or reset one of the runnable examples:
 *
 *   bun run example <todo|store> [run|install|generate|test|check|reset] [--open] [--fix]
 *   bun run example <todo|store> why <generated path>
 *
 * `run` is the default (`bun run example:todo`). Every child runs in its own process group, so Ctrl+C
 * stops all of it, including the temporary Engine the starter CLI may start and its template servers.
 */
import { spawn } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { delimiter, join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const ROOT = resolve(import.meta.dir, "../../..");
/**
 * The compilers that ship with this checkout; they must win over any `dryv-py` or `dryv-ts` the user
 * has installed.
 */
const PYTHON_COMPILER_BIN = join(
  ROOT,
  "source/plugins/authoring/python/compiler/.venv/bin",
);
const TYPESCRIPT_COMPILER_BIN = join(
  ROOT,
  "source/plugins/authoring/typescript/compiler/bin",
);
/** What `bun run setup` builds; both authoring languages need their part of it. */
const SETUP_OUTPUTS = [
  join(PYTHON_COMPILER_BIN, "dryv-py"),
  join(ROOT, "source/plugins/authoring/typescript/author/dist/index.js"),
];
const PORTS = { todo: 8001, store: 8002 } as const;
const ACTIONS = [
  "run",
  "install",
  "generate",
  "test",
  "check",
  "reset",
  "why",
] as const;
const USAGE = `Usage: bun run example <${Object.keys(PORTS).join("|")}> [${ACTIONS.join("|")}] [--open (run)] [--fix (check)] [<generated path> (why)]`;
/** Folders people write. Formatters and linters are only ever pointed at these, never `_generated/`. */
const SOURCES = ["app", "tests", "contracts", "web"];
const PYTHON_FILES = "**/*.py";
const PRETTIER_FILES = "**/*.{ts,html,css}";
const STOP_TIMEOUT_MS = 5000;
/**
 * A project may only use packs inside its own folder, so an example that names `.packs` gets a fresh
 * copy of the shared packs there.
 */
const PACK_COPY = ".packs";
const SHARED_PACKS = ["backend", "web"];
/** Git's empty blob: lets a throwaway index list a file without writing anything to the repository. */
const EMPTY_BLOB = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391";

export type Action = (typeof ACTIONS)[number];

export interface Example {
  readonly name: string;
  readonly directory: string;
  readonly defaultPort: number;
}

export interface Command {
  readonly example: Example;
  readonly action: Action;
  readonly open: boolean;
  readonly fix: boolean;
  /** The generated file `why` explains. */
  readonly path?: string;
}

/** A failure the user can act on: printed as one line, without a stack trace. */
export class ExampleError extends Error {
  constructor(
    message: string,
    readonly exitCode = 1,
  ) {
    super(message);
  }
}

function isExampleName(name: string): name is keyof typeof PORTS {
  return Object.hasOwn(PORTS, name);
}

export function parseCommand(argv: readonly string[]): Command {
  const open = argv.includes("--open");
  const fix = argv.includes("--fix");
  const [name, action = "run", ...rest] = argv.filter(
    (a) => a !== "--open" && a !== "--fix",
  );
  if (name === undefined) throw new ExampleError(USAGE);
  if (!isExampleName(name))
    throw new ExampleError(`Unknown example "${name}". ${USAGE}`);
  const known = ACTIONS.find((candidate) => candidate === action);
  const path = known === "why" ? rest.shift() : undefined;
  if (known === "why" && path === undefined)
    throw new ExampleError(`why needs a generated path. ${USAGE}`);
  if (known === undefined || rest.length > 0)
    throw new ExampleError(
      `Unknown arguments "${[action, ...rest].join(" ")}". ${USAGE}`,
    );
  if (fix && known !== "check")
    throw new ExampleError(`--fix only applies to check. ${USAGE}`);
  return {
    example: {
      name,
      directory: join(ROOT, "examples", name),
      defaultPort: PORTS[name],
    },
    action: known,
    open,
    fix,
    ...(path === undefined ? {} : { path }),
  };
}

export function resolvePort(
  fallback: number,
  env: NodeJS.ProcessEnv = process.env,
): number {
  const raw = env.PORT?.trim();
  if (!raw) return fallback;
  const port = Number(raw);
  if (!Number.isInteger(port) || port < 1 || port > 65_535)
    throw new ExampleError(
      `PORT must be a number from 1 to 65535, not "${raw}"`,
    );
  return port;
}

export function requireTools(
  which: (tool: string) => string | null = (tool) => Bun.which(tool),
): void {
  const missing = ["bun", "uv", "git"].filter((tool) => which(tool) === null);
  if (missing.length > 0)
    throw new ExampleError(
      `Missing ${missing.join(", ")}: install ${missing.length === 1 ? "it" : "them"} and put ${missing.length === 1 ? "it" : "them"} on PATH`,
    );
}

/** Keep a checkout's examples away from another revision already serving on 8750. */
export async function exampleEngineEnvironment(
  base: NodeJS.ProcessEnv = process.env,
): Promise<NodeJS.ProcessEnv> {
  if (base.DRYV_API_URL || base.DRYV_CLI?.trim()) return {};
  const port = await new Promise<number>((resolve, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      server.close(() => {
        if (!address || typeof address === "string")
          reject(new ExampleError("Could not select a local Engine port"));
        else resolve(address.port);
      });
    });
  });
  return { DRYV_EXAMPLE_ENGINE_PORT: String(port) };
}

export async function assertPortFree(port: number): Promise<void> {
  await new Promise<void>((done, fail) => {
    const server = createServer();
    server.once("error", () =>
      fail(
        new ExampleError(
          `Port ${port} is already in use. Stop what is using it, or choose another: PORT=${port + 100} bun run example ...`,
        ),
      ),
    );
    server.listen(port, "127.0.0.1", () => server.close(() => done()));
  });
}

/** Delete what generation and running created. Nothing else is touched. */
export function resetExample(directory: string): void {
  for (const name of ["_generated", "data", PACK_COPY])
    rmSync(join(directory, name), { recursive: true, force: true });
}

export function childEnvironment(
  base: NodeJS.ProcessEnv = process.env,
): NodeJS.ProcessEnv {
  const env: NodeJS.ProcessEnv = {
    ...base,
    PATH: [PYTHON_COMPILER_BIN, TYPESCRIPT_COMPILER_BIN, base.PATH]
      .filter(Boolean)
      .join(delimiter),
  };
  // An activated virtualenv must not redirect `uv` away from the example's own environment.
  delete env.VIRTUAL_ENV;
  return env;
}

const groups = new Set<number>();

function signalGroup(pid: number, signal: NodeJS.Signals | 0): boolean {
  try {
    process.kill(-pid, signal);
    return true;
  } catch {
    return false;
  }
}

/** Start a command as the leader of a new process group; `exit` resolves with its exit code. */
export function start(
  command: readonly string[],
  cwd: string,
  env: NodeJS.ProcessEnv = {},
) {
  const [program = "", ...args] = command;
  const child = spawn(program, args, {
    cwd,
    env: { ...childEnvironment(), ...env },
    stdio: ["ignore", "inherit", "inherit"],
    detached: true,
  });
  if (child.pid !== undefined) groups.add(child.pid);
  const exit = new Promise<number>((done, fail) => {
    child.once("error", (error) =>
      fail(new ExampleError(`Could not start ${program}: ${error.message}`)),
    );
    child.once("exit", (code) => done(code ?? 1));
  });
  return { pid: child.pid, exit };
}

/** Stop every process started here, forcing any that ignore the request. */
export async function stopAll(): Promise<void> {
  const pids = [...groups];
  groups.clear();
  for (const pid of pids) signalGroup(pid, "SIGTERM");
  const deadline = Date.now() + STOP_TIMEOUT_MS;
  while (pids.some((pid) => signalGroup(pid, 0)) && Date.now() < deadline)
    await Bun.sleep(100);
  for (const pid of pids) signalGroup(pid, "SIGKILL");
}

export async function step(
  label: string,
  command: readonly string[],
  cwd: string,
  hint = "see the output above",
  env: NodeJS.ProcessEnv = {},
): Promise<void> {
  console.log(`\n> ${label}`);
  const code = await start(command, cwd, env).exit;
  if (code !== 0)
    throw new ExampleError(`${label} failed (exit ${code}); ${hint}`, code);
}

export async function install({ directory }: Example): Promise<void> {
  await step("Install Python dependencies", ["uv", "sync"], directory);
  if (existsSync(join(directory, "package.json")))
    await step("Install web dependencies", ["bun", "install"], directory);
}

/** The handwritten folders that contain files matching `pattern`. */
function sourcesWith(directory: string, pattern: string): string[] {
  return SOURCES.filter((folder) => {
    const path = join(directory, folder);
    return (
      existsSync(path) && !new Bun.Glob(pattern).scanSync(path).next().done
    );
  });
}

/**
 * Format and lint the handwritten code, using this checkout's Ruff and Prettier. Each tool is only
 * given folders with files in its language, so contracts may be written in either.
 */
export function styleSteps(
  directory: string,
  fix: boolean,
): { readonly label: string; readonly command: readonly string[] }[] {
  const python = sourcesWith(directory, PYTHON_FILES);
  const web = sourcesWith(directory, PRETTIER_FILES);
  const ruff = join(PYTHON_COMPILER_BIN, "ruff");
  const prettier = join(ROOT, "node_modules/.bin/prettier");
  const steps: { label: string; command: string[] }[] = [];
  if (python.length > 0) {
    const lint = {
      label: fix ? "Fix Python lint" : "Lint Python",
      command: [ruff, "check", ...(fix ? ["--fix"] : []), ...python],
    };
    const format = {
      label: fix ? "Format Python" : "Check Python formatting",
      command: [ruff, "format", ...(fix ? [] : ["--check"]), ...python],
    };
    // Lint fixes can leave code unformatted, so formatting goes last when writing.
    steps.push(...(fix ? [lint, format] : [format, lint]));
  }
  if (web.length > 0)
    steps.push({
      label: fix
        ? "Format TypeScript and web files"
        : "Check TypeScript and web formatting",
      command: [prettier, fix ? "--write" : "--check", ...web],
    });
  return steps;
}

async function checkWebTypes(directory: string): Promise<void> {
  if (existsSync(join(directory, "tsconfig.json")))
    await step(
      "Check TypeScript types",
      ["bunx", "tsc", "-p", "tsconfig.json"],
      directory,
    );
}

async function check(example: Example, fix: boolean): Promise<void> {
  const { name, directory } = example;
  await install(example);
  const hint = fix
    ? "fix what is listed above by hand"
    : `see the output above, or run \`bun run example ${name} check --fix\``;
  for (const { label, command } of styleSteps(directory, fix))
    await step(label, command, directory, hint);
  // Handwritten code imports generated code, so type checks need it to be current.
  await generate(example);
  const python = sourcesWith(directory, PYTHON_FILES);
  if (python.length > 0)
    await step(
      "Check Python types",
      [
        join(ROOT, "node_modules/.bin/pyright"),
        "--pythonpath",
        join(directory, ".venv/bin/python"),
        ...python,
      ],
      directory,
    );
  await checkWebTypes(directory);
}

/**
 * Copy the shared packs into the example and return the environment the CLI needs to read them. The
 * copy is ignored by git, and the CLI lists files with git, so it is given a private index that names
 * the copied files. The repository's own index is not touched.
 */
export function preparePacks(directory: string): NodeJS.ProcessEnv {
  const project = readFileSync(join(directory, "dryv.yaml"), "utf8");
  if (!project.includes(PACK_COPY)) return {};
  const copy = join(directory, PACK_COPY);
  rmSync(copy, { recursive: true, force: true });
  mkdirSync(copy);
  const files: string[] = [];
  for (const pack of SHARED_PACKS) {
    const source = join(ROOT, "examples/packs", pack);
    for (const part of ["dryv.pack.yaml", "templates"])
      cpSync(join(source, part), join(copy, pack, part), { recursive: true });
    for (const file of new Bun.Glob("**/*").scanSync({
      cwd: join(copy, pack),
      dot: true,
    }))
      files.push(`${PACK_COPY}/${pack}/${file}`);
  }
  const git = (args: string[], env: NodeJS.ProcessEnv, input = "") => {
    const result = Bun.spawnSync(["git", ...args], {
      cwd: directory,
      env: { ...process.env, ...env },
      stdin: Buffer.from(input),
    });
    if (result.exitCode !== 0)
      throw new ExampleError(`git failed: ${result.stderr.toString().trim()}`);
    return result.stdout.toString().trim();
  };
  const prefix = git(["rev-parse", "--show-prefix"], {});
  const env = { GIT_INDEX_FILE: join(copy, ".git-index") };
  git(
    ["update-index", "--add", "--index-info"],
    env,
    files.map((file) => `100644 ${EMPTY_BLOB}\t${prefix}${file}\n`).join(""),
  );
  return env;
}

/** The starter CLI, pointed at one example. */
function cli(directory: string, ...args: string[]): string[] {
  return [...cliCommand(), ...args, "--root", directory, "--yes"];
}

/** Trust and generate (running the packs' actions), then build the web page. */
export async function generate({ name, directory }: Example): Promise<void> {
  // The CLI lists the project's files with git; without it, it would upload .venv too.
  const git = Bun.spawnSync(["git", "rev-parse", "--is-inside-work-tree"], {
    cwd: directory,
    stdout: "ignore",
    stderr: "ignore",
  });
  if (git.exitCode !== 0)
    throw new ExampleError(
      "Examples need a git checkout: clone the repository instead of downloading an archive",
    );
  if (!SETUP_OUTPUTS.every((path) => existsSync(path)))
    throw new ExampleError(
      "The Dryv compilers are not installed: run `bun run setup` first",
    );
  const env = {
    ...preparePacks(directory),
    ...(await exampleEngineEnvironment()),
  };
  await step(
    "Trust the example",
    cli(directory, "trust"),
    directory,
    undefined,
    env,
  );
  // After a reset the CLI still remembers the deleted files and reports them as edited by hand.
  // With no _generated/ there is nothing to lose, so they are simply written again.
  const fresh = !existsSync(join(directory, "_generated"));
  await step(
    "Generate",
    cli(directory, "generate", ...(fresh ? ["--conflicts", "overwrite"] : [])),
    directory,
    `see the output above for the failing step or generation action. If you edited generated files, run \`bun run example ${name} reset\``,
    env,
  );
  if (existsSync(join(directory, "web/main.ts")))
    await step(
      "Build the web page",
      ["bun", "build", "web/main.ts", "--outdir", "_generated/static"],
      directory,
    );
}

function openBrowser(url: string): void {
  const opener =
    process.platform === "darwin"
      ? "open"
      : process.platform === "win32"
        ? "explorer"
        : "xdg-open";
  if (Bun.which(opener) === null) {
    console.log(`Could not find ${opener}; open ${url} yourself.`);
    return;
  }
  Bun.spawn([opener, url], { stdout: "ignore", stderr: "ignore" }).unref();
}

async function serve(
  { directory }: Example,
  port: number,
  open: boolean,
): Promise<void> {
  const url = `http://127.0.0.1:${port}`;
  console.log("\n> Start the application");
  const server = start(
    [
      "uv",
      "run",
      "uvicorn",
      "app.main:app",
      "--host",
      "127.0.0.1",
      "--port",
      String(port),
    ],
    directory,
  );
  let exited: number | null = null;
  void server.exit.then((code) => {
    exited = code;
  });
  while (exited === null) {
    try {
      await fetch(url);
      console.log(`\nReady: ${url}  (API page: ${url}/docs)\nCtrl+C stops it.`);
      if (open) openBrowser(url);
      break;
    } catch {
      await Bun.sleep(200);
    }
  }
  const code = await server.exit;
  throw new ExampleError(
    `The application stopped (exit ${code}); see the output above`,
    code || 1,
  );
}

export async function execute({
  example,
  action,
  open,
  fix,
  path,
}: Command): Promise<void> {
  if (!existsSync(join(example.directory, "dryv.yaml")))
    throw new ExampleError(
      `examples/${example.name} has no dryv.yaml; update your checkout`,
    );
  if (action === "reset") {
    resetExample(example.directory);
    console.log(
      `Removed _generated/, data/ and ${PACK_COPY}/ from examples/${example.name}`,
    );
    return;
  }
  requireTools();
  if (action === "install") return install(example);
  if (action === "check") return check(example, fix);
  if (path !== undefined)
    return step(
      `Explain ${path}`,
      cli(example.directory, "why", path),
      example.directory,
      "generate the example first, and give a path such as _generated/db/schema.sql",
      {
        ...preparePacks(example.directory),
        ...(await exampleEngineEnvironment()),
      },
    );
  // Checked before the slow steps so a busy port fails at once.
  const port = action === "run" ? resolvePort(example.defaultPort) : null;
  if (port !== null) await assertPortFree(port);
  await install(example);
  await generate(example);
  if (action === "test") {
    await step(
      "Run the tests",
      ["uv", "run", "pytest", "-q"],
      example.directory,
    );
    await checkWebTypes(example.directory);
  }
  if (port !== null) await serve(example, port, open);
}

/** Run a command to completion, stopping every child on a signal or a failure. Returns the exit code. */
export async function runCommand(command: () => Command): Promise<number> {
  let stopping = false;
  for (const [signal, code] of [
    ["SIGINT", 130],
    ["SIGTERM", 143],
    ["SIGHUP", 129],
  ] as const)
    process.on(signal, () => {
      if (stopping) return;
      stopping = true;
      void stopAll().then(() => process.exit(code));
    });
  try {
    await execute(command());
    return 0;
  } catch (error) {
    // After a signal, the failing child is expected; the handler above sets the exit code.
    if (stopping) await new Promise(() => {});
    if (!(error instanceof ExampleError)) throw error;
    console.error(`example: ${error.message}`);
    return error.exitCode;
  } finally {
    if (!stopping) await stopAll();
  }
}

if (import.meta.main)
  process.exit(await runCommand(() => parseCommand(process.argv.slice(2))));
