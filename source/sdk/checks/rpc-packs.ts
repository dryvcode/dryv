#!/usr/bin/env bun
/**
 * Generate the Rust types and JSON-RPC packs with the real CLI for two contracts. Both must
 * compile without warnings; in the full one the client also calls the server. The Python packs
 * must type-check, and the Engine's contract (source/engine/contract) is generated and its Rust client calls the
 * Engine through the Python server over stdio.
 *
 *   bun source/sdk/checks/rpc-packs.ts          # --keep leaves the project for inspection
 */
import {
  cpSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { parseDocument } from "yaml";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const ROOT = resolve(import.meta.dir, "../../..");
const FIXTURE = join(ROOT, "source/sdk/tests/fixtures/projects/rpc-packs");

const FIXTURES = join(ROOT, "source/sdk/tests/fixtures/projects");
const MINIMAL = join(FIXTURES, "rpc-packs-minimal", "dryv.ir.yaml");
const cli = cliCommand();
const CRATES = ["shared", "types", "server", "client", "cli", "mcp"];

/** Strict settings for the generated TypeScript client against the runtime in this checkout. */
function tsconfig(project: string, full: boolean): string {
  return JSON.stringify({
    compilerOptions: {
      target: "ESNext",
      module: "Preserve",
      moduleResolution: "Bundler",
      strict: true,
      noUnusedLocals: true,
      noEmit: true,
      skipLibCheck: true,
      allowImportingTsExtensions: true,
      typeRoots: [join(ROOT, "node_modules/@types")],
      types: ["bun"],
      paths: {
        "@fixture/daemon/*": [join(project, "generated/ts/src/*")],
        "@dryvcode/jsonrpc-runtime": [
          join(ROOT, "source/runtime/jsonrpc/typescript/src/index.ts"),
        ],
      },
    },
    include: full ? ["generated/ts/src", "wire.ts"] : ["generated/ts/src"],
  });
}

/** The second contract takes its local crates from a root Cargo workspace. */
function useWorkspace(project: string): void {
  const settings = join(project, "dryv.yaml");
  const text = readFileSync(settings, "utf8")
    .replaceAll(/runtime_dependency: .*/g, "workspace_dependencies: true")
    .replaceAll(/\n\s+(shared_)?types_dependency: .*/g, "");
  writeFileSync(settings, text);
  const members = CRATES.map((crate) => `"generated/${crate}"`).join(", ");
  writeFileSync(
    join(project, "Cargo.toml"),
    `[workspace]
resolver = "2"
members = [${members}]

[workspace.dependencies]
dryv-jsonrpc-runtime = { path = "runtime" }
fixture-shared = { path = "generated/shared" }
fixture-types = { path = "generated/types" }
`,
  );
}

/** Every step in order; the first failure stops. */
function run(
  env: Record<string, string | undefined>,
  steps: [cwd: string, args: string[]][],
): boolean {
  return steps.every(
    ([cwd, args]) =>
      Bun.spawnSync(args, { cwd, env, stdout: "inherit", stderr: "inherit" })
        .exitCode === 0,
  );
}

/** A virtual environment with the runtime and the generated packages, then strict mypy. */
function pythonSteps(
  work: string,
  project: string,
  extra: string[],
): [cwd: string, args: string[]][] {
  const python = join(work, "venv", "bin", "python");
  return [
    [work, ["uv", "venv", "-q", join(work, "venv")]],
    [
      project,
      [
        ...["uv", "pip", "install", "-q", "--python", python, "mypy"],
        join(ROOT, "source/runtime/jsonrpc/python"),
        "./generated/python-types",
        "./generated/python-server",
        ...extra,
      ],
    ],
    [
      work,
      [
        ...[python, "-m", "mypy", "--strict", "--no-incremental"],
        ...["-p", "dryv_types", "-p", "dryv_rpc_server"],
      ],
    ],
  ];
}

const TS_COMPILER = join(ROOT, "source/plugins/authoring/typescript/compiler");

/** The Engine's own contract and server, driven by the generated Rust client. */
function checkEngine(work: string): boolean {
  const project = join(work, "source/engine/contract");
  cpSync(join(ROOT, "source/engine/contract"), project, {
    recursive: true,
    filter: (path) => !path.endsWith("/generated"),
  });
  cpSync(join(FIXTURES, "engine-rpc/app"), join(project, "app"), {
    recursive: true,
  });
  cpSync(join(ROOT, "packs"), join(project, "packs"), { recursive: true });
  copyRuntime(join(work, "source/runtime/jsonrpc/rust"));
  const env = {
    ...process.env,
    XDG_STATE_HOME: join(work, "state"),
    ENGINE_PYTHON: join(work, "venv", "bin", "python"),
    ENGINE_SERVER: join(project, "dryv_engine_stdio.py"),
    SAMPLE_PROJECT: join(
      ROOT,
      "source/engine/python/engine/tests/fixtures/projects/quickstart",
    ),
    PYTHON_COMPILER: join(work, "venv", "bin", "dryv-py"),
    PYTHON_SOURCE: join(work, "sources/python/author.py"),
    TYPESCRIPT_COMPILER: `node ${join(TS_COMPILER, "dist/bin/dryv-ts.js")}`,
    TYPESCRIPT_SOURCE: join(work, "sources/typescript/author.ts"),
  };
  // The authored sources resolve their SDK as a user's project would.
  cpSync(join(FIXTURES, "engine-rpc/sources"), join(work, "sources"), {
    recursive: true,
  });
  mkdirSync(join(work, "node_modules/@dryvcode"), { recursive: true });
  symlinkSync(
    join(ROOT, "source/plugins/authoring/typescript/author"),
    join(work, "node_modules/@dryvcode/author"),
  );
  return run(env, [
    [ROOT, [...cli, "trust", "--root", project, "--yes"]],
    [project, [...cli, "generate", "--yes"]],
    ...["rust-types", "rust-client"].map((crate): [string, string[]] => [
      join(project, "generated", crate),
      ["cargo", "clippy", "--", "-D", "warnings"],
    ]),
    ...pythonSteps(work, project, [
      join(ROOT, "source/engine/python/engine"),
      join(ROOT, "source/engine/python/api"),
      join(ROOT, "source/plugins/templating/jinja"),
      join(ROOT, "source/plugins/authoring/python/author"),
      join(ROOT, "source/plugins/authoring/python/compiler"),
      "pytest",
    ]),
    [
      project,
      [
        ...[env.ENGINE_PYTHON, "-m", "pytest", "-q", "-c", "/dev/null"],
        ...["--rootdir", ".", "tests"],
      ],
    ],
    [TS_COMPILER, ["bun", "run", "build"]],
    [join(project, "app/rust"), ["cargo", "test"]],
  ]);
}

function copyRuntime(to: string): void {
  cpSync(join(ROOT, "source/runtime/jsonrpc/rust"), to, {
    recursive: true,
    filter: (path) => !path.endsWith("/target"),
  });
}

function check(work: string, contract: string | null): boolean {
  const project = join(work, "project");
  cpSync(FIXTURE, project, { recursive: true });
  if (contract !== null) {
    useWorkspace(project);
    cpSync(contract, join(project, "dryv.ir.yaml"));
    // The status-only contract exposes its own Operation to agents.
    const settings = join(project, "dryv.yaml");
    const usage = parseDocument(readFileSync(settings, "utf8"));
    usage.setIn(["packs", "mcp", "inputs", "operations"], ["jobs.status"]);
    writeFileSync(settings, usage.toString());
  }
  cpSync(join(ROOT, "packs"), join(project, "packs"), { recursive: true });
  copyRuntime(join(project, "runtime"));
  writeFileSync(
    join(project, "tsconfig.json"),
    tsconfig(project, contract === null),
  );
  // Trust and CLI bookkeeping for the temporary project stay out of the user's own state.
  const env = { ...process.env, XDG_STATE_HOME: join(work, "state") };
  const lint: [string, string[]][] = CRATES.map((crate) => [
    join(project, "generated", crate),
    ["cargo", "clippy", "--", "-D", "warnings"],
  ]);
  const steps: [cwd: string, args: string[]][] = [
    [ROOT, [...cli, "trust", "--root", project, "--yes"]],
    [project, [...cli, "generate", "--yes"]],
    [project, [...cli, "generate", "--check"]],
    ...lint,
    [project, [join(ROOT, "node_modules/.bin/tsc"), "-p", "tsconfig.json"]],
    ...pythonSteps(work, project, []),
  ];
  // The handwritten daemon implements the full contract only.
  if (contract === null)
    steps.push(
      [project, [join(work, "venv", "bin", "python"), "wire.py"]],
      [project, ["bun", "wire.ts"]],
      [join(project, "app"), ["cargo", "test"]],
    );
  else {
    const tests = join(project, "generated/cli/tests");
    mkdirSync(tests, { recursive: true });
    cpSync(join(FIXTURES, "rpc-packs-minimal/cli.rs"), join(tests, "cli.rs"));
    steps.push([project, ["cargo", "test", "-p", "fixture-cli"]]);
  }
  return run(env, steps);
}

/** A filtered consumer re-exports the provider's schema, including nested uses. */
function checkSharedTypes(work: string): boolean {
  const project = join(work, "project");
  cpSync(join(FIXTURES, "shared-rust-types"), project, { recursive: true });
  cpSync(join(ROOT, "packs"), join(project, "packs"), { recursive: true });
  const env = { ...process.env, XDG_STATE_HOME: join(work, "state") };
  const types = join(project, "generated/types");
  if (
    !run(env, [
      [ROOT, [...cli, "trust", "--root", project, "--yes"]],
      [project, [...cli, "generate", "--yes"]],
      [project, [...cli, "generate", "--check"]],
    ])
  )
    return false;
  mkdirSync(join(types, "tests"), { recursive: true });
  cpSync(join(project, "wire.rs"), join(types, "tests/wire.rs"));
  return run(env, [
    [
      join(project, "generated/shared"),
      ["cargo", "clippy", "--", "-D", "warnings"],
    ],
    [types, ["cargo", "clippy", "--tests", "--", "-D", "warnings"]],
    [types, ["cargo", "test"]],
  ]);
}

let failed = false;
const checks = [
  checkSharedTypes,
  (work: string) => check(work, null),
  (work: string) => check(work, MINIMAL),
  checkEngine,
];
for (const passes of checks) {
  const work = mkdtempSync(join(tmpdir(), "dryv-rpc-packs-"));
  const passed = passes(work);
  failed ||= !passed;
  if (!passed || process.argv.includes("--keep"))
    console.log(`Project kept at ${work}`);
  else rmSync(work, { recursive: true, force: true });
}
process.exit(failed ? 1 : 0);
