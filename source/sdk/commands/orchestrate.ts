#!/usr/bin/env bun
import { spawnSync } from "node:child_process";
import {
  chmodSync,
  existsSync,
  mkdirSync,
  readFileSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { supportedRuntime } from "./launch.mjs";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
type Step = { name: string; cwd: string; args: string[] };
const sourcePython = [
  "source/engine/python/engine",
  "source/engine/python/api",
  "source/plugins/authoring/python/author",
  "source/plugins/authoring/python/compiler",
  "source/plugins/templating/jinja",
].map((path) => join(root, path));
const examplePython: string[] = [];
const sourceBun = [
  "source/cli",
  "source/plugins/authoring/typescript/author",
  "source/plugins/authoring/typescript/compiler",
  "source/plugins/templating/handlebars",
  "source/plugins/templating/liquid",
  "source/plugins/templating/mustache",
].map((path) => join(root, path));
const exampleBun: string[] = [];

export type Result = { readonly name: string; readonly code: number };
export function aggregateFailures(results: readonly Result[]): string[] {
  return results
    .filter((result) => result.code !== 0)
    .map((result) => result.name);
}
export function selectedSourcePythonProjects(): string[] {
  return [...sourcePython];
}
export function selectedSourceBunProjects(): string[] {
  return [...sourceBun];
}
export function selectedExampleProjects(): string[] {
  return [...examplePython, ...exampleBun];
}
export function hasAllRendererConnections(value: unknown): boolean {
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
export function runBounded<T>(
  items: readonly T[],
  concurrency: number,
  task: (item: T) => Promise<void>,
): Promise<void> {
  let cursor = 0;
  async function worker(): Promise<void> {
    while (cursor < items.length) {
      const item = items[cursor++];
      if (item !== undefined) await task(item);
    }
  }
  return Promise.all(
    Array.from(
      { length: Math.min(Math.max(1, concurrency), items.length) },
      worker,
    ),
  ).then(() => undefined);
}

export interface FullCheckTasks {
  source(): Promise<boolean>;
  examples(): Promise<boolean>;
  infrastructure(): Promise<boolean>;
}

export interface FullCheckResults {
  source: boolean;
  examples: boolean;
  infrastructure: boolean;
}

/** Source and example checks share service ports; container checks use their own port. */
export async function runFullChecks(
  tasks: FullCheckTasks,
): Promise<FullCheckResults> {
  const infrastructure = tasks.infrastructure();
  const source = await tasks.source();
  const examples = await tasks.examples();
  return { source, examples, infrastructure: await infrastructure };
}

async function run(step: Step): Promise<Result> {
  console.log(`\n▶ ${step.name}`);
  try {
    const process_ = Bun.spawn(step.args, {
      cwd: step.cwd,
      stdout: "inherit",
      stderr: "inherit",
    });
    return { name: step.name, code: await process_.exited };
  } catch (error) {
    console.error(
      `${step.name}: ${error instanceof Error ? error.message : String(error)}`,
    );
    return { name: step.name, code: 127 };
  }
}

async function group(
  label: string,
  steps: readonly Step[],
  concurrency = 4,
): Promise<boolean> {
  console.log(
    `\n━━ ${label} (${steps.length} tasks, concurrency ${concurrency}) ━━`,
  );
  const results: Result[] = [];
  await runBounded(steps, concurrency, async (step) => {
    results.push(await run(step));
  });
  const failures = aggregateFailures(results);
  for (const failure of failures) console.error(`✖ ${failure}`);
  console.log(
    failures.length
      ? `${failures.length}/${steps.length} failed`
      : `${steps.length}/${steps.length} passed`,
  );
  return failures.length === 0;
}

const py = (cwd: string, name: string, ...args: string[]): Step => ({
  name: `${name}: ${relative(cwd)}`,
  cwd,
  args: ["uv", "run", ...args],
});
const bun = (cwd: string, name: string, ...args: string[]): Step => ({
  name: `${name}: ${relative(cwd)}`,
  cwd,
  args: ["bun", ...args],
});
const relative = (path: string) => path.slice(root.length + 1);

function formatSteps(write: boolean): Step[] {
  const mode = write ? ["--write"] : [];
  return [
    {
      name: "Biome JS/TS/JSON",
      cwd: root,
      args: ["bun", "x", "@biomejs/biome", "format", ...mode, ...biomePaths],
    },
    {
      name: "Prettier YAML/Markdown",
      cwd: root,
      args: [
        "bun",
        "x",
        "prettier",
        ...(write ? ["--write"] : ["--check"]),
        "--ignore-path",
        ".gitignore",
        // Keeps generated output out of the check.
        "--ignore-path",
        "examples/.gitignore",
        ...prettierPaths,
      ],
    },
    {
      name: "Python tooling and examples format",
      cwd: root,
      args: [
        "uv",
        "run",
        "--project",
        "source/plugins/authoring/python/compiler",
        "ruff",
        "format",
        ...(write ? [] : ["--check"]),
        "examples",
        "source/sdk",
      ],
    },
    {
      name: "Prettier example and pack-test sources",
      cwd: root,
      args: [
        "bun",
        "x",
        "prettier",
        ...(write ? ["--write"] : ["--check"]),
        "--ignore-path",
        ".gitignore",
        // Some of these folders do not exist in every checkout.
        "--no-error-on-unmatched-pattern",
        ...exampleSourcePaths,
      ],
    },
    ...sourcePython.map((cwd) =>
      py(
        cwd,
        "Ruff format",
        "ruff",
        "format",
        ...(write ? [] : ["--check"]),
        ".",
      ),
    ),
  ];
}

export function docsValidationSteps(): Step[] {
  return [
    {
      name: "Docs links and paths",
      cwd: root,
      args: ["bun", "source/sdk/checks/docs.ts"],
    },
  ];
}

const biomePaths = [
  "package.json",
  "biome.json",
  "source/sdk",
  "source/cli",
  "source/plugins/authoring/typescript/author",
  "source/plugins/authoring/typescript/compiler",
  "source/plugins/templating/handlebars",
  "source/plugins/templating/liquid",
  "source/plugins/templating/mustache",
];
const biomeSourcePaths = [
  "package.json",
  "biome.json",
  "source/sdk",
  "source/cli",
  "source/plugins/authoring/typescript/author",
  "source/plugins/authoring/typescript/compiler",
  "source/plugins/templating/handlebars",
  "source/plugins/templating/liquid",
  "source/plugins/templating/mustache",
];
const prettierPaths = [
  "README.md",
  "AGENTS.md",
  "CONTRIBUTING.md",
  ".github/**/*.md",
  "docs/**/*.md",
  "source/**/*.md",
  "source/**/*.yaml",
  "assets/**/*.md",
  "deploy/**/*.md",
  "examples/**/*.md",
  "examples/**/*.yaml",
  "examples/**/*.json",
  "deploy/**/*.yaml",
  ".github/**/*.yml",
  "!**/.next/**",
  "!examples/packs/**/tests/fixture/**",
  // Frozen copy of a retired example pack's test project; kept byte for byte.
  "!source/engine/python/engine/tests/fixtures/packs/zod/tests/fixture/**",
  "!source/engine/conformance/cases/**/input/**",
];

/** Handwritten code in examples and pack tests; Ruff formats their Python with the rest of `examples`. */
const exampleSourcePaths = [
  "examples/!(packs)/{contracts,web,tests,app}/**/*.{ts,html,css}",
  "examples/packs/*/tests/**/*.ts",
  "!**/_generated/**",
  "!**/data/**",
  "!**/node_modules/**",
];

/** Generates both examples through a temporary Engine on the default ports. */
const EXAMPLE_TYPES = "Example and pack-test sources (strict)";

function qualitySteps(kind: "lint" | "typecheck" | "test"): Step[] {
  if (kind === "lint")
    return [
      {
        name: "Import boundaries",
        cwd: root,
        args: ["bun", "run", "check:imports"],
      },
      {
        name: "Biome lint JS/TS/JSON",
        cwd: root,
        args: [
          "bun",
          "x",
          "@biomejs/biome",
          "lint",
          "--max-diagnostics=none",
          ...biomeSourcePaths,
        ],
      },
      ...sourcePython.map((cwd) => py(cwd, "Ruff lint", "ruff", "check", ".")),
      {
        name: "Python tooling and examples lint",
        cwd: root,
        args: [
          "uv",
          "run",
          "--project",
          "source/plugins/authoring/python/compiler",
          "ruff",
          "check",
          "examples",
          "source/sdk",
        ],
      },
    ];
  if (kind === "typecheck")
    return [
      {
        name: "Repository tooling TypeScript",
        cwd: root,
        args: ["bun", "run", "typecheck:sdk"],
      },
      ...sourceBun.map((cwd) => bun(cwd, "TypeScript", "run", "typecheck")),
      {
        name: EXAMPLE_TYPES,
        cwd: root,
        args: ["bun", "source/sdk/checks/examples.ts", "--types"],
      },
      {
        name: "Python author consumer typing",
        cwd: root,
        args: [
          "uv",
          "run",
          "--project",
          "source/plugins/authoring/python/compiler",
          "python",
          "source/plugins/authoring/python/compiler/tests/consumers/check.py",
          "--typing-only",
        ],
      },
      {
        name: "Python mypy and editor types",
        cwd: root,
        args: ["bun", "run", "typecheck:python"],
      },
    ];
  return [
    ...sourceBun.map((cwd) => bun(cwd, "Tests", "run", "test")),
    ...sourcePython.map((cwd) => py(cwd, "Pytest", "pytest", "-q")),
    {
      name: "JSON-RPC runtime",
      cwd: root,
      args: ["bun", "source/sdk/checks/runtime.ts"],
    },
  ];
}

// The CLI quickstart and both pack suites start a temporary Engine on the default
// port. A second suite must not borrow an Engine whose owner is about to exit.
export function testStages(
  extra: readonly Step[] = [],
): [string, Step[], number?][] {
  const cli = join(root, "source/cli");
  // The Jinja stdio check cold-starts a second Python interpreter. Keep its
  // timeout meaningful by running it after the high-concurrency build/test wave.
  const jinja = join(root, "source/plugins/templating/jinja");
  const tests = qualitySteps("test");
  const serial = [
    ...tests.filter((step) => step.cwd === cli),
    {
      name: "Rust RPC packs",
      cwd: root,
      args: ["bun", "source/sdk/checks/rpc-packs.ts"],
    },
    {
      name: "SQLite pack",
      cwd: root,
      args: ["bun", "source/sdk/checks/sqlite-pack.ts"],
    },
    ...tests.filter((step) => step.cwd === jinja),
  ];
  return [
    [
      "test",
      [
        ...tests.filter((step) => step.cwd !== cli && step.cwd !== jinja),
        ...extra,
      ],
    ],
    ["CLI and pack tests (shared Engine port)", serial, 1],
  ];
}

async function stages(
  entries: readonly [string, readonly Step[], number?][],
): Promise<boolean> {
  const outcomes = await Promise.all(
    entries.map(([label, steps, concurrency]) =>
      group(label, steps, concurrency),
    ),
  );
  return outcomes.every(Boolean);
}

async function check(): Promise<boolean> {
  // The compiler's typecheck and build both run `author:build`, which rewrites the author's dist.
  // Running them at the same time races on that directory, so they share one serial stage.
  const compiler = join(root, "source/plugins/authoring/typescript/compiler");
  const builds = sourceBun.flatMap((cwd) => [
    ...(cwd === compiler ? [bun(cwd, "TypeScript", "run", "typecheck")] : []),
    bun(cwd, "Build", "run", "build"),
  ]);
  const smoke = [
    bun(
      join(root, "source/plugins/authoring/typescript/author"),
      "Author smoke",
      "run",
      "smoke",
    ),
    bun(
      join(root, "source/plugins/authoring/typescript/compiler"),
      "Compiler smoke",
      "run",
      "smoke",
    ),
  ];
  const docs = docsValidationSteps();
  const consumerChecks: Step[] = [
    {
      name: "Python author/compiler consumer regressions",
      cwd: root,
      args: [
        "uv",
        "run",
        "--project",
        "source/plugins/authoring/python/compiler",
        "python",
        "source/plugins/authoring/python/compiler/tests/consumers/check.py",
        "--runtime-only",
      ],
    },
    {
      name: "Interaction/theme vocabulary regressions",
      cwd: root,
      args: [
        "python3",
        "source/engine/python/engine/tests/fixtures/interaction/tests/check.py",
      ],
    },
  ];
  // Compiler and parity tests import the built author package, including
  // after a worktree switch where dist can still reflect another branch.
  const built = await group("typecheck and build (serial)", builds, 1);
  const parallel = await stages([
    ["format:check", formatSteps(false)],
    ["lint", qualitySteps("lint")],
    [
      "typecheck",
      qualitySteps("typecheck").filter(
        (step) =>
          step.name !== EXAMPLE_TYPES &&
          (step.cwd !== compiler ||
            step.name !== `TypeScript: ${relative(compiler)}`),
      ),
    ],
    ...testStages(consumerChecks),
    ["package smoke", smoke],
    ["docs", docs],
    [
      "orchestrator tests",
      [
        {
          name: "Command orchestration tests",
          cwd: root,
          args: ["bun", "run", "test:orchestration"],
        },
      ],
    ],
  ]);
  // The CLI tests start their own temporary Engine on the same ports, and whichever stops first
  // takes it away from the other. The builds also rewrite the author dist the examples import.
  const examplesTyped = await stages([
    [
      "example types (after the parallel stages)",
      qualitySteps("typecheck").filter((step) => step.name === EXAMPLE_TYPES),
    ],
  ]);
  return built && parallel && examplesTyped;
}

async function examples(): Promise<boolean> {
  let api: ReturnType<typeof Bun.spawn> | null = null;
  let apiReady = false;
  try {
    const ready = async () => {
      try {
        const response = await fetch("http://127.0.0.1:8750/");
        return response.ok && hasAllRendererConnections(await response.json());
      } catch {
        return false;
      }
    };
    apiReady = await ready();
    if (!apiReady) {
      try {
        api = Bun.spawn(
          [
            "setsid",
            "uv",
            "run",
            "--project",
            "source/engine/python/api",
            "dryv-api",
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            "8750",
          ],
          { cwd: root, stdout: "inherit", stderr: "inherit" },
        );
        for (let attempt = 0; attempt < 80; attempt++) {
          if (await ready()) {
            apiReady = true;
            break;
          }
          if (api.exitCode !== null) break;
          await Bun.sleep(500);
        }
      } catch (error) {
        console.error(
          `Could not start API for example checks: ${error instanceof Error ? error.message : String(error)}`,
        );
      }
    }
    if (!apiReady)
      console.error(
        "Example checks could not start or discover the API renderers on port 8750",
      );
    const steps: Step[] = [
      {
        name: "Pack generation fixtures",
        cwd: root,
        args: ["bun", "source/sdk/checks/packs.ts", "--all"],
      },
      {
        name: "Example projects and generated output",
        cwd: root,
        args: ["bun", "source/sdk/checks/examples.ts", "--verify-generated"],
      },
    ];
    const checksOk = await group("Generation and example checks", steps, 1);
    return apiReady && checksOk;
  } finally {
    if (api) {
      try {
        process.kill(-api.pid, "SIGTERM");
      } catch {
        /* already exited */
      }
      await Promise.race([api.exited, Bun.sleep(5000)]);
      if (api.exitCode === null) {
        try {
          process.kill(-api.pid, "SIGKILL");
        } catch {
          /* already exited */
        }
      }
    }
  }
}

async function infra(): Promise<boolean> {
  const builds: Step[] = [
    {
      name: "Build engine image",
      cwd: root,
      args: [
        "docker",
        "build",
        "-f",
        "deploy/engine/Dockerfile",
        "-t",
        "dryv-engine:local",
        ".",
      ],
    },
  ];
  const buildOk = await group("Docker image builds", builds, 1);
  if (!buildOk) return false;
  const suffix = `${process.pid}`;
  const engine = `dryv-smoke-engine-${suffix}`;
  const docker = (args: string[]) => {
    try {
      return Bun.spawnSync(["docker", ...args], {
        cwd: root,
        stdout: "inherit",
        stderr: "inherit",
      }).exitCode;
    } catch (error) {
      console.error(
        `docker ${args.join(" ")}: ${error instanceof Error ? error.message : String(error)}`,
      );
      return 127;
    }
  };
  let ok = false;
  try {
    if (
      docker([
        "run",
        "-d",
        "--name",
        engine,
        "-p",
        "127.0.0.1:18731:8750",
        "dryv-engine:local",
      ]) !== 0
    )
      return false;
    let engineReady = false;
    for (let attempt = 0; attempt < 40 && !engineReady; attempt++) {
      try {
        engineReady ||= (await fetch("http://127.0.0.1:18731/")).ok;
      } catch {
        /* poll */
      }
      if (!engineReady) await Bun.sleep(1500);
    }
    ok = engineReady;
    console.log(`Docker health: engine=${engineReady}`);
    if (!engineReady) {
      console.error("Engine container logs:");
      docker(["logs", engine]);
    }
    return ok;
  } finally {
    docker(["rm", "-f", engine]);
  }
}

export type SetupRuntime = "node" | "bun" | "deno";
export interface SetupOptions {
  readonly runtime: SetupRuntime;
  readonly pythonManager: "pip" | "uv";
  readonly python: string;
  readonly environment?: string;
}

export function parseSetupOptions(
  args: readonly string[],
  defaults: Partial<SetupOptions> = {},
): SetupOptions {
  let runtime: SetupRuntime = process.versions.deno
    ? "deno"
    : process.versions.bun
      ? "bun"
      : "node";
  let pythonManager: "pip" | "uv" =
    defaults.pythonManager ?? (process.versions.bun ? "uv" : "pip");
  let environment = defaults.environment;
  let python =
    defaults.python ?? (process.platform === "win32" ? "python" : "python3");
  for (let index = 0; index < args.length; index++) {
    const option = args[index];
    const value = args[++index];
    if (
      option === "--runtime" &&
      (value === "node" || value === "bun" || value === "deno")
    )
      runtime = value;
    else if (
      option === "--python-manager" &&
      (value === "pip" || value === "uv")
    )
      pythonManager = value;
    else if (option === "--python" && value) python = value;
    else if (option === "--venv" && value) environment = value;
    else
      throw new Error(
        `Invalid setup option: ${option}. Use --runtime node|bun|deno, --python-manager pip|uv, --python <executable>, --venv <directory>.`,
      );
  }
  return {
    runtime,
    pythonManager,
    python,
    ...(environment === undefined ? {} : { environment }),
  };
}

function atLeastVersion(
  version: string,
  minimum: readonly [number, number, number],
): boolean {
  const match = version.match(/(\d+)\.(\d+)\.(\d+)/);
  if (!match) return false;
  const [major, minor, patch] = match.slice(1).map(Number);
  if (major === undefined || minor === undefined || patch === undefined)
    return false;
  return (
    major > minimum[0] ||
    (major === minimum[0] &&
      (minor > minimum[1] || (minor === minimum[1] && patch >= minimum[2])))
  );
}

/** Cache is data, never executable shell configuration. Explicit flags override it. */
export function readSetupCache(path: string): Partial<SetupOptions> {
  try {
    const value: unknown = JSON.parse(readFileSync(path, "utf8"));
    if (typeof value !== "object" || value === null)
      throw new Error("expected an object");
    const args: string[] = [];
    for (const [field, option] of [
      ["runtime", "--runtime"],
      ["pythonManager", "--python-manager"],
      ["python", "--python"],
      ["environment", "--venv"],
    ] as const) {
      if (!(field in value)) continue;
      const item: unknown = Reflect.get(value, field);
      if (typeof item !== "string") throw new Error(`invalid ${field}`);
      args.push(option, String(item));
    }
    return parseSetupOptions(args);
  } catch (error) {
    if (!(error instanceof Error && "code" in error && error.code === "ENOENT"))
      console.error(
        `Ignoring invalid setup cache: ${error instanceof Error ? error.message : String(error)}`,
      );
    return {};
  }
}

interface SetupProbeResult {
  readonly status: number | null;
  readonly stdout: string;
}

export function availableSetupDefaults(
  cached: Partial<SetupOptions>,
  probe: (executable: string, args: string[]) => SetupProbeResult = (
    executable,
    args,
  ) => spawnSync(executable, args, { encoding: "utf8" }),
): Partial<SetupOptions> {
  const uv = probe("uv", ["--version"]);
  const hasUv = uv.status === 0 && atLeastVersion(uv.stdout, [0, 9, 0]);
  const python = [
    cached.python,
    process.platform === "win32" ? "python" : "python3",
    "python",
  ].find((candidate) => {
    if (!candidate) return false;
    const result = probe(candidate, [
      "-c",
      "import sys; print(f'{sys.implementation.name} {sys.version_info.major}.{sys.version_info.minor}')",
    ]);
    return (
      result.status === 0 && /^cpython 3\.(11|12|13|14)\s*$/.test(result.stdout)
    );
  });
  return {
    ...cached,
    pythonManager:
      cached.pythonManager === "pip" ? "pip" : hasUv ? "uv" : "pip",
    ...(python ? { python } : {}),
  };
}

export function setupRuntimeSupported(
  runtime: SetupRuntime,
  version: string,
): boolean {
  return supportedRuntime(runtime, version);
}

// Pass uv the exact interpreter setup tested, even when uv resolves the bare name differently.
export function setupUvCommands(
  python: string,
  environment: string,
  run: (args: readonly string[]) => string,
) {
  const executable = run([python, "-c", "import sys; print(sys.executable)"]);
  return {
    venv: ["uv", "venv", "--python", executable, environment],
    sync: ["uv", "sync", "--locked", "--python", executable],
  };
}

/** Setup for generation; contributor quality commands retain their existing Bun/uv toolchain. */
export async function setupCheckout(options: SetupOptions): Promise<void> {
  const runSetup = (command: readonly string[], cwd = root): string => {
    const [executable, ...args] = command;
    if (!executable) throw new Error("empty setup command");
    console.log(`▶ ${command.join(" ")}`);
    const result = spawnSync(executable, args, {
      cwd,
      encoding: "utf8",
      maxBuffer: 64 * 1024 * 1024,
    });
    if (result.stdout) process.stdout.write(result.stdout);
    if (result.stderr) process.stderr.write(result.stderr);
    if (result.error) throw result.error;
    if (result.status !== 0)
      throw new Error(
        `Setup command failed (${result.status}): ${command.join(" ")}`,
      );
    return result.stdout.trim();
  };
  const version = runSetup([options.runtime, "--version"]);
  if (!setupRuntimeSupported(options.runtime, version))
    throw new Error(
      "Setup requires Node >=22.18.0, Bun >=1.4.2 or Deno >=2.5.6.",
    );
  const pythonVersion = runSetup([
    options.python,
    "-c",
    "import sys; print('.'.join(map(str, sys.version_info[:3])))",
  ]);
  const [pythonMajor, pythonMinor] = pythonVersion.split(".").map(Number);
  if (
    pythonMajor !== 3 ||
    pythonMinor === undefined ||
    pythonMinor < 11 ||
    pythonMinor > 14
  )
    throw new Error("Setup supports Python 3.11 through 3.14.");
  if (
    options.runtime === "node" &&
    !atLeastVersion(runSetup(["npm", "--version"]), [10, 9, 3])
  )
    throw new Error("Node setup requires npm >=10.9.3.");
  if (
    options.pythonManager === "uv" &&
    !atLeastVersion(runSetup(["uv", "--version"]), [0, 9, 0])
  )
    throw new Error("uv setup requires uv >=0.9.0.");
  const runtimeExecutable = runSetup(
    options.runtime === "deno"
      ? ["deno", "eval", "console.log(Deno.execPath())"]
      : [options.runtime, "-p", "process.execPath"],
  );
  const js = (file: string, ...args: string[]): string[] => [
    runtimeExecutable,
    ...(options.runtime === "deno" ? ["run", "-A"] : []),
    file,
    ...args,
  ];
  // Lifecycle scripts in packages use the contributor toolchain; builds below use the selected runtime.
  if (options.runtime === "node")
    runSetup(["npm", "install", "--ignore-scripts", "--package-lock=false"]);
  else if (options.runtime === "bun")
    runSetup(["bun", "install", "--ignore-scripts", "--frozen-lockfile"]);
  else {
    mkdirSync(join(root, ".dryv"), { recursive: true });
    runSetup(["deno", "install", "--lock", join(root, ".dryv/deno.lock")]);
  }
  const tsc = join(root, "node_modules/typescript/bin/tsc");
  const alias = join(root, "node_modules/tsc-alias/dist/bin/index.js");
  for (const component of [
    "source/plugins/authoring/typescript/author",
    "source/plugins/authoring/typescript/compiler",
    "source/plugins/templating/handlebars",
    "source/plugins/templating/liquid",
    "source/plugins/templating/mustache",
    "source/cli",
  ]) {
    const cwd = join(root, component);
    runSetup(js(tsc, "-p", "tsconfig.build.json"), cwd);
    if (component.includes("authoring/typescript"))
      runSetup(js(alias, "-p", "tsconfig.build.json"), cwd);
  }
  finishCliBuild();
  // Deno resolves workspaces without creating npm-style links; compiler discovery also needs those links.
  mkdirSync(join(root, "node_modules/@dryvcode"), { recursive: true });
  for (const name of ["author", "compiler"]) {
    const target = join(root, "node_modules/@dryvcode", name);
    if (!existsSync(target))
      symlinkSync(
        join(root, "source/plugins/authoring/typescript", name),
        target,
        process.platform === "win32" ? "junction" : "dir",
      );
  }
  if (process.platform !== "win32")
    chmodSync(
      join(
        root,
        "source/plugins/authoring/typescript/compiler/dist/bin/dryv-ts.js",
      ),
      0o755,
    );
  const environment =
    options.environment === undefined
      ? join(root, ".dryv/venv")
      : resolve(root, options.environment);
  const bin = join(
    environment,
    process.platform === "win32" ? "Scripts" : "bin",
  );
  const python = join(
    bin,
    process.platform === "win32" ? "python.exe" : "python",
  );
  const uv =
    options.pythonManager === "uv"
      ? setupUvCommands(options.python, environment, runSetup)
      : undefined;
  if (!existsSync(python)) {
    if (uv) runSetup(uv.venv);
    else runSetup([options.python, "-m", "venv", environment]);
  }
  if (!existsSync(join(environment, "pyvenv.cfg")))
    throw new Error(
      `Refusing to install outside a virtual environment: ${environment}`,
    );
  const environmentVersion = runSetup([
    python,
    "-c",
    "import sys; print('.'.join(map(str, sys.version_info[:2])))",
  ]);
  if (environmentVersion !== `${pythonMajor}.${pythonMinor}`)
    throw new Error(
      `Existing venv uses Python ${environmentVersion}, but setup selected ${pythonMajor}.${pythonMinor}; select another --venv directory.`,
    );
  const localPackages = sourcePython.flatMap((directory) => [
    "--editable",
    directory,
  ]);
  if (options.pythonManager === "uv")
    runSetup(["uv", "pip", "install", "--python", python, ...localPackages]);
  else {
    const pip = spawnSync(python, ["-m", "pip", "--version"], {
      encoding: "utf8",
    });
    if (pip.status !== 0) runSetup([python, "-m", "ensurepip", "--upgrade"]);
    runSetup([python, "-m", "pip", "install", "pip>=24.0"]);
    runSetup([python, "-m", "pip", "install", ...localPackages]);
  }
  if (uv) {
    for (const directory of sourcePython) runSetup(uv.sync, directory);
  }
  const servers = [
    {
      name: "jinja",
      command: [
        join(
          bin,
          process.platform === "win32" ? "dryv-jinja.exe" : "dryv-jinja",
        ),
      ],
    },
    ...["handlebars", "mustache", "liquid"].map((name) => ({
      name,
      command: js(
        join(
          root,
          `source/plugins/templating/${name}/dist/bin/dryv-${name}.js`,
        ),
      ),
    })),
  ];
  mkdirSync(join(root, ".dryv"), { recursive: true });
  writeFileSync(
    join(root, ".dryv/servers.json"),
    `${JSON.stringify(
      {
        apiVersion: "dryv.server/v1alpha1",
        servers: servers.map(({ name, command }) => ({
          kind: "TEMPLATE_SERVER",
          name,
          command,
        })),
      },
      null,
      2,
    )}\n`,
  );
  writeFileSync(
    join(root, ".dryv/runtime.json"),
    `${JSON.stringify(
      { python, templateServer: join(root, ".dryv/servers.json") },
      null,
      2,
    )}\n`,
  );
  installEngineStdio(python, options.pythonManager, runSetup);
  writeFileSync(
    join(root, ".dryv/setup.json"),
    `${JSON.stringify(options, null, 2)}\n`,
  );
  console.log(
    `Ready. Run ${js("source/cli/dist/bin/dryv.js").join(" ")} --help\nPython environment: ${environment}\nSetup paths are local and Git-ignored. Rerun setup after moving the checkout.`,
  );
}

/** Generates the Engine's stdio packages and installs `dryv-engine-stdio` in the tool venv. */
function installEngineStdio(
  python: string,
  manager: SetupOptions["pythonManager"],
  runSetup: (command: readonly string[]) => string,
): void {
  const contract = join(root, "source/engine/contract");
  runSetup([
    python,
    join(contract, "build.py"),
    "--template-server",
    join(root, ".dryv/servers.json"),
  ]);
  const packages = [
    join(root, "source/runtime/jsonrpc/python"),
    join(contract, "generated/python-types"),
    join(contract, "generated/python-server"),
    contract,
    // Named again so one resolve satisfies the packages' dependencies on them.
    join(root, "source/engine/python/engine"),
    join(root, "source/engine/python/api"),
  ].flatMap((directory) => ["--editable", directory]);
  runSetup(
    manager === "uv"
      ? ["uv", "pip", "install", "--python", python, ...packages]
      : [python, "-m", "pip", "install", ...packages],
  );
}

interface BuildMetadata {
  readonly version: string;
}

/** The emitted version import copies package.json; its aliases must be relative to dist itself. */
function finishCliBuild(): void {
  const metadata: BuildMetadata = JSON.parse(
    readFileSync(join(root, "source/cli/package.json"), "utf8"),
  );
  writeFileSync(
    join(root, "source/cli/dist/package.json"),
    `${JSON.stringify(
      {
        type: "module",
        private: true,
        version: metadata.version,
        imports: { "#root/*": "./*" },
      },
      null,
      2,
    )}\n`,
  );
}

export async function main(
  command = process.argv[2] ?? "check",
): Promise<number> {
  if (command === "build-cli") {
    const result = spawnSync(
      process.execPath,
      [
        ...(process.versions.deno ? ["run", "-A"] : []),
        join(root, "node_modules/typescript/bin/tsc"),
        "-p",
        join(root, "source/cli/tsconfig.build.json"),
      ],
      { cwd: root, stdio: "inherit" },
    );
    if (result.error) throw result.error;
    if (result.status !== 0) return result.status ?? 1;
    finishCliBuild();
    return 0;
  }
  if (command === "setup") {
    if (
      process.argv
        .slice(3)
        .some((value) => value === "--help" || value === "-h")
    ) {
      console.log(`Setup for checkout-based generation
Usage: <runtime> source/sdk/commands/orchestrate.ts setup [options]
  --runtime node|bun|deno       JavaScript runtime (defaults to the invoking runtime)
  --python-manager pip|uv      Python installer (cached choice, otherwise available uv or pip)
  --python <executable>        Python interpreter (default python3, or python on Windows)
  --venv <directory>           Tool venv (default .dryv/venv, relative to this checkout)
Requires Node >=22.18.0 + npm >=10.9.3, Bun >=1.4.2 or Deno >=2.5.6;
Python 3.11–3.14; pip >=24.0 in a venv, or uv >=0.9.0. Git must be on PATH.
Local launch settings and the default tool venv are ignored under .dryv/.
Successful choices are cached in .dryv/setup.json; explicit flags override them.
Contributor quality commands continue to require Bun and uv.`);
      return 0;
    }
    await setupCheckout(
      parseSetupOptions(
        process.argv.slice(3),
        availableSetupDefaults(readSetupCache(join(root, ".dryv/setup.json"))),
      ),
    );
    return 0;
  }
  if (command === "format" || command === "format:check")
    return (await group(command, formatSteps(command === "format"))) ? 0 : 1;
  if (command === "test") {
    const passed = await stages(testStages());
    return passed ? 0 : 1;
  }
  if (command === "lint" || command === "typecheck")
    return (await group(command, qualitySteps(command))) ? 0 : 1;
  if (command === "setup-python")
    return (await group(
      "Python environment setup",
      [...sourcePython, ...examplePython].map((cwd) => ({
        name: `uv sync: ${relative(cwd)}`,
        cwd,
        args: ["uv", "sync"],
      })),
    ))
      ? 0
      : 1;
  if (command === "check") return (await check()) ? 0 : 1;
  if (command === "examples") return (await examples()) ? 0 : 1;
  if (command === "infra") return (await infra()) ? 0 : 1;
  if (command === "all") {
    const {
      source: sourceOk,
      examples: examplesOk,
      infrastructure: infraOk,
    } = await runFullChecks({
      source: check,
      examples,
      infrastructure: infra,
    });
    console.log(
      `Full check results: source=${sourceOk}, examples=${examplesOk}, infrastructure=${infraOk}`,
    );
    return sourceOk && examplesOk && infraOk ? 0 : 1;
  }
  throw new Error(`Unknown command: ${command}`);
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
)
  process.exitCode = await main();
