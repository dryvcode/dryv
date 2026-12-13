#!/usr/bin/env bun
/**
 * Generate the Rust types and JSON-RPC packs with the real CLI for two contracts. Both must
 * compile without warnings; in the full one the client also calls the server.
 *
 *   bun source/sdk/checks/rpc-packs.ts          # --keep leaves the project for inspection
 */
import {
  cpSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const ROOT = resolve(import.meta.dir, "../../..");
const FIXTURE = join(ROOT, "source/sdk/tests/fixtures/projects/rpc-packs");

const FIXTURES = join(ROOT, "source/sdk/tests/fixtures/projects");
const MINIMAL = join(FIXTURES, "rpc-packs-minimal", "dryv.ir.yaml");
const cli = cliCommand();
const CRATES = ["shared", "types", "server", "client", "cli", "mcp"];

/** Strict settings for the generated TypeScript client against the runtime in this checkout. */
function tsconfig(project: string): string {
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
    include: ["generated/ts/src"],
  });
}

/** The second contract takes its local crates from a root Cargo workspace. */
function useWorkspace(project: string): void {
  const settings = join(project, "dryv.yaml");
  const text = readFileSync(settings, "utf8")
    .replaceAll(/runtime_dependency: .*/g, "workspace_dependencies: true")
    .replaceAll(/\n\s+(shared_)?types_dependency: .*/g, "")
    .replace(
      "shared_types_crate: fixture-shared",
      "shared_types_crate: fixture-shared\n      workspace_dependencies: true",
    );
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

function check(work: string, contract: string | null): boolean {
  const project = join(work, "project");
  cpSync(FIXTURE, project, { recursive: true });
  if (contract !== null) {
    useWorkspace(project);
    cpSync(contract, join(project, "dryv.ir.yaml"));
    // The status-only contract exposes its own Operation to agents.
    const settings = join(project, "dryv.yaml");
    writeFileSync(
      settings,
      readFileSync(settings, "utf8").replace("[users.get]", "[jobs.status]"),
    );
  }
  cpSync(join(ROOT, "packs"), join(project, "packs"), { recursive: true });
  cpSync(join(ROOT, "source/runtime/jsonrpc/rust"), join(project, "runtime"), {
    recursive: true,
    filter: (path) => !path.endsWith("/target"),
  });
  writeFileSync(join(project, "tsconfig.json"), tsconfig(project));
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
  ];
  // The handwritten daemon implements the full contract only.
  if (contract === null) steps.push([join(project, "app"), ["cargo", "test"]]);
  return steps.every(
    ([cwd, args]) =>
      Bun.spawnSync(args, { cwd, env, stdout: "inherit", stderr: "inherit" })
        .exitCode === 0,
  );
}

let failed = false;
for (const contract of [null, MINIMAL]) {
  const work = mkdtempSync(join(tmpdir(), "dryv-rpc-packs-"));
  const passed = check(work, contract);
  failed ||= !passed;
  if (!passed || process.argv.includes("--keep"))
    console.log(`Project kept at ${work}`);
  else rmSync(work, { recursive: true, force: true });
}
process.exit(failed ? 1 : 0);
