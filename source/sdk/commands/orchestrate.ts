#!/usr/bin/env bun
import { join, resolve } from "node:path";

const root = resolve(import.meta.dir, "../../..");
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
    ["test", [...qualitySteps("test"), ...consumerChecks]],
    ["typecheck and build (serial)", builds, 1],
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
  return parallel && examplesTyped;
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

export async function main(
  command = process.argv[2] ?? "check",
): Promise<number> {
  if (command === "format" || command === "format:check")
    return (await group(command, formatSteps(command === "format"))) ? 0 : 1;
  if (command === "lint" || command === "typecheck" || command === "test")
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

if (import.meta.main) process.exit(await main());
