#!/usr/bin/env bun
/**
 * Verify the runnable examples.
 *
 *   bun source/sdk/checks/examples.ts [<name> ...]   all six steps below, for every example by default
 *   bun source/sdk/checks/examples.ts --types        only strictly typecheck handwritten example and
 *                                                    pack-test source
 *
 *   1. no generated or runtime file is tracked by git;
 *   2. two clean copies of the example generate byte-identical output;
 *   3. generating again changes nothing, and the output in the checkout (if any) was not edited;
 *   4. strict Pyright and `tsc --strict` on contracts, handwritten and generated code;
 *   5. the example's tests;
 *   6. the application starts and serves its page and `/docs`.
 *
 * Generation, installation and process handling are the ones `bun run example` uses.
 * `--verify-generated` is accepted and means the default.
 */
import { createHash } from "node:crypto";
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { dirname, join, relative, resolve } from "node:path";
import {
  type Example,
  generate,
  install,
  start,
  step,
  stopAll,
} from "#repo/source/sdk/commands/example.ts";

const ROOT = resolve(import.meta.dir, "../../..");
const PYTHON = join(
  ROOT,
  "source/plugins/authoring/python/compiler/.venv/bin/python",
);
const SERVER_TIMEOUT_MS = 60_000;
/** Caches that tools leave beside generated files; they are not generated output. */
const CACHES = /(^|\/)(__pycache__|node_modules|\.ruff_cache|\.pytest_cache)\//;

/** Paths under examples/ that are produced by generation or a run and must stay untracked. */
export function trackedOutput(paths: readonly string[]): string[] {
  return paths.filter((path) =>
    /^examples\/.*\/(_generated|data)\//.test(path),
  );
}

function assertOutputUntracked(): void {
  const listed = Bun.spawnSync(["git", "ls-files", "-z", "examples"], {
    cwd: ROOT,
  });
  if (listed.exitCode !== 0) throw new Error("git ls-files examples failed");
  const tracked = trackedOutput(listed.stdout.toString().split("\0"));
  if (tracked.length > 0)
    throw new Error(
      `Generated or runtime files are tracked by git. Remove them with \`git rm --cached\`:\n  ${tracked.join("\n  ")}`,
    );
}

export interface TypeTarget {
  /** Folder holding handwritten code, relative to the repository root. */
  readonly source: string;
  /** Set for a runnable example: its code imports generated output, so it is generated first. */
  readonly example?: string;
}

function folders(path: string): string[] {
  if (!existsSync(path)) return [];
  return readdirSync(path, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name)
    .sort();
}

/**
 * What can be typechecked from a checkout. A pack fixture's other code imports generated output, so the
 * pack runner (`packs.ts`) typechecks it after generating.
 */
export function typeTargets(root: string): TypeTarget[] {
  const targets: TypeTarget[] = [];
  const add = (source: string, example?: string) => {
    if (existsSync(join(root, source)))
      targets.push(example ? { source, example } : { source });
  };
  for (const name of folders(join(root, "examples"))) {
    if (!existsSync(join(root, "examples", name, "dryv.yaml"))) continue;
    for (const folder of ["contracts", "app", "tests", "web"])
      add(`examples/${name}/${folder}`, name);
  }
  for (const name of folders(join(root, "examples/packs")))
    add(`examples/packs/${name}/tests/fixture/contracts`);
  return targets;
}

function sourceFiles(directory: string, extension: string): string[] {
  return [...new Bun.Glob(`**/*${extension}`).scanSync(directory)].map((file) =>
    join(directory, file),
  );
}

/** Pyright in strict mode over `sources`, whatever configuration lives next to them. */
export function strictPyright(
  sources: readonly string[],
  python: string,
  importRoots: readonly string[],
): boolean {
  const temporary = mkdtempSync(join(tmpdir(), "dryv-pyright-"));
  try {
    // Pyright only accepts paths relative to its configuration file.
    const local = (path: string) => relative(temporary, path);
    const config = join(temporary, "pyrightconfig.json");
    writeFileSync(
      config,
      JSON.stringify({
        pythonVersion: "3.11",
        typeCheckingMode: "strict",
        include: sources.map(local),
        extraPaths: [
          ...importRoots,
          join(ROOT, "source/plugins/authoring/python/author/src"),
        ].map(local),
      }),
    );
    return passes([
      join(ROOT, "node_modules/.bin/pyright"),
      "--project",
      config,
      "--pythonpath",
      python,
    ]);
  } finally {
    rmSync(temporary, { recursive: true, force: true });
  }
}

function passes(command: string[], cwd = ROOT): boolean {
  return (
    Bun.spawnSync(command, { cwd, stdout: "inherit", stderr: "inherit" })
      .exitCode === 0
  );
}

/** `tsc --strict`, through the nearest project configuration when there is one. */
function strictTsc(directory: string): boolean {
  const tsc = join(ROOT, "node_modules/.bin/tsc");
  const project = join(dirname(directory), "tsconfig.json");
  if (existsSync(project))
    return passes([tsc, "-p", project, "--strict", "--noEmit"]);
  const temporary = mkdtempSync(join(tmpdir(), "dryv-tsc-"));
  try {
    const config = join(temporary, "tsconfig.json");
    writeFileSync(
      config,
      JSON.stringify({
        compilerOptions: {
          target: "ESNext",
          module: "Preserve",
          moduleResolution: "Bundler",
          strict: true,
          noEmit: true,
          allowImportingTsExtensions: true,
          types: [],
          paths: {
            "@dryvcode/author": [
              join(
                ROOT,
                "source/plugins/authoring/typescript/author/src/index.ts",
              ),
            ],
          },
        },
        files: sourceFiles(directory, ".ts"),
      }),
    );
    return passes([tsc, "-p", config]);
  } finally {
    rmSync(temporary, { recursive: true, force: true });
  }
}

function typecheckSources(): void {
  const failures: string[] = [];
  const targets = typeTargets(ROOT);
  const examples = new Set(targets.flatMap((target) => target.example ?? []));
  for (const name of examples) {
    console.log(`Generating examples/${name} for type checks`);
    if (!passes(["bun", "source/sdk/commands/example.ts", name, "generate"]))
      failures.push(`examples/${name}: generate`);
  }
  for (const { source, example } of targets) {
    const directory = join(ROOT, source);
    const project = dirname(directory);
    if (sourceFiles(directory, ".py").length > 0) {
      console.log(`Pyright strict: ${source}`);
      const python = example
        ? join(ROOT, "examples", example, ".venv/bin/python")
        : PYTHON;
      if (!strictPyright([directory], python, [directory, project]))
        failures.push(`${source}: pyright`);
    }
    // A runnable example has one tsconfig.json covering all of its TypeScript.
    if (!example && sourceFiles(directory, ".ts").length > 0) {
      console.log(`tsc strict: ${source}`);
      if (!strictTsc(directory)) failures.push(`${source}: tsc`);
    }
  }
  for (const name of examples) {
    const directory = join(ROOT, "examples", name);
    if (!existsSync(join(directory, "tsconfig.json"))) continue;
    console.log(`tsc strict: examples/${name}`);
    if (!strictTsc(join(directory, "web")))
      failures.push(`examples/${name}: tsc`);
  }
  if (failures.length > 0)
    throw new Error(`Type errors in:\n  ${failures.join("\n  ")}`);
  console.log(`✓ ${targets.length} source folder(s) typechecked`);
}

/** The runnable examples: every folder in examples/ with a dryv.yaml. */
export function exampleNames(root: string): string[] {
  return folders(join(root, "examples")).filter((name) =>
    existsSync(join(root, "examples", name, "dryv.yaml")),
  );
}

/** A content hash for every file below `directory`, keyed by relative path. */
export function snapshot(directory: string): Map<string, string> {
  const files = new Map<string, string>();
  if (!existsSync(directory)) return files;
  for (const file of new Bun.Glob("**/*").scanSync({
    cwd: directory,
    dot: true,
  })) {
    if (CACHES.test(file)) continue;
    files.set(
      file,
      createHash("sha256")
        .update(readFileSync(join(directory, file)))
        .digest("hex"),
    );
  }
  return files;
}

/** Files that were added, removed or changed between two snapshots. */
export function differences(
  expected: ReadonlyMap<string, string>,
  actual: ReadonlyMap<string, string>,
): string[] {
  return [...new Set([...expected.keys(), ...actual.keys()])]
    .filter((file) => expected.get(file) !== actual.get(file))
    .sort();
}

function assertSame(
  expected: ReadonlyMap<string, string>,
  actual: ReadonlyMap<string, string>,
  message: string,
): void {
  const changed = differences(expected, actual);
  if (changed.length > 0)
    throw new Error(`${message}:\n  ${changed.join("\n  ")}`);
}

/**
 * Copy an example's source files (never output, data or installed dependencies) into a new checkout
 * under `parent`. `source/` is linked beside it so the example's relative dependencies still resolve.
 */
function cleanCopy(name: string, parent: string): Example {
  const listed = Bun.spawnSync(
    [
      "git",
      "ls-files",
      "-z",
      "--cached",
      "--others",
      "--exclude-standard",
      `examples/${name}`,
    ],
    { cwd: ROOT },
  );
  if (listed.exitCode !== 0) throw new Error("git ls-files failed");
  const files = listed.stdout.toString().split("\0").filter(Boolean);
  for (const file of [...files, ".gitignore", "examples/.gitignore"]) {
    if (!existsSync(join(ROOT, file))) continue;
    mkdirSync(dirname(join(parent, file)), { recursive: true });
    cpSync(join(ROOT, file), join(parent, file));
  }
  symlinkSync(join(ROOT, "source"), join(parent, "source"));
  if (Bun.spawnSync(["git", "init", "-q"], { cwd: parent }).exitCode !== 0)
    throw new Error("git init failed");
  return { name, directory: join(parent, "examples", name), defaultPort: 0 };
}

async function freePort(): Promise<number> {
  return new Promise((done, fail) => {
    const server = createServer();
    server.once("error", fail);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      const port = typeof address === "object" && address ? address.port : 0;
      server.close(() => done(port));
    });
  });
}

function typecheckCopy({ directory }: Example): void {
  const python = ["contracts", "app", "tests", "_generated"]
    .map((folder) => join(directory, folder))
    .filter(
      (folder) => existsSync(folder) && sourceFiles(folder, ".py").length > 0,
    );
  const failed: string[] = [];
  if (
    !strictPyright(python, join(directory, ".venv/bin/python"), [
      directory,
      // pytest puts the tests folder on the path, and contracts/ is its own import root.
      join(directory, "contracts"),
      join(directory, "tests"),
    ])
  )
    failed.push("Pyright");
  if (
    existsSync(join(directory, "tsconfig.json")) &&
    !strictTsc(join(directory, "web"))
  )
    failed.push("tsc");
  if (failed.length > 0)
    throw new Error(`${failed.join(" and ")} reported errors`);
}

/** Start the application, request its page and `/docs`, and stop it. */
async function smoke({ directory }: Example): Promise<void> {
  const port = await freePort();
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
  try {
    const url = `http://127.0.0.1:${port}`;
    const deadline = Date.now() + SERVER_TIMEOUT_MS;
    for (;;) {
      if (exited !== null)
        throw new Error(`the application stopped (exit ${exited})`);
      try {
        await fetch(url);
        break;
      } catch {
        if (Date.now() > deadline)
          throw new Error("the application did not start");
        await Bun.sleep(200);
      }
    }
    for (const path of ["/", "/docs"]) {
      const response = await fetch(`${url}${path}`);
      if (!response.ok)
        throw new Error(`GET ${path} returned HTTP ${response.status}`);
    }
  } finally {
    await stopAll();
  }
}

async function stage(
  name: string,
  label: string,
  action: () => void | Promise<void>,
): Promise<void> {
  console.log(`\n== examples/${name}: ${label}`);
  try {
    await action();
  } catch (error) {
    const reason = error instanceof Error ? error.message : String(error);
    throw new Error(`examples/${name}: ${label} failed: ${reason}`);
  }
}

/** Steps 2 to 6 for one example, in copies below `temporary`. */
async function verify(name: string, temporary: string): Promise<void> {
  const copies = ["first", "second"].map((copy) =>
    cleanCopy(name, join(temporary, name, copy)),
  );
  const [first, second] = copies as [Example, Example];
  const output = (example: Example) =>
    snapshot(join(example.directory, "_generated"));
  await stage(name, "step 2 (generate twice from clean copies)", async () => {
    for (const copy of copies) {
      await install(copy);
      await generate(copy);
    }
    if (output(first).size === 0) throw new Error("nothing was generated");
    assertSame(output(first), output(second), "the two copies differ");
  });
  await stage(name, "step 3 (generate again, no changes)", async () => {
    await generate(first);
    assertSame(output(second), output(first), "generating again changed files");
    const checkout = join(ROOT, "examples", name, "_generated");
    if (existsSync(checkout))
      assertSame(
        output(first),
        snapshot(checkout),
        `examples/${name}/_generated differs from a fresh generation (edited by hand, or out of date; run \`bun run example ${name} reset\` then \`bun run example ${name} generate\`)`,
      );
  });
  await stage(name, "step 4 (strict type checks)", () => typecheckCopy(first));
  await stage(name, "step 5 (tests)", () =>
    step("Run the tests", ["uv", "run", "pytest", "-q"], first.directory),
  );
  await stage(name, "step 6 (start the application)", () => smoke(first));
}

async function main(): Promise<number> {
  const args = process.argv.slice(2);
  const names = args.filter((name) => !name.startsWith("--"));
  const known = exampleNames(ROOT);
  const unknown = names.filter((name) => !known.includes(name));
  if (unknown.length > 0)
    throw new Error(`Unknown example: ${unknown.join(", ")}`);
  console.log("== step 1 (no generated files tracked)");
  assertOutputUntracked();
  if (args.includes("--types")) {
    typecheckSources();
    return 0;
  }
  const started = Date.now();
  const temporary = mkdtempSync(join(tmpdir(), "dryv-examples-"));
  // Trust approvals and CLI records for the copies are thrown away with them.
  process.env.DRYV_STATE_HOME = join(temporary, "state");
  const clean = async () => {
    await stopAll();
    rmSync(temporary, { recursive: true, force: true });
  };
  let interrupted = false;
  for (const [signal, code] of [
    ["SIGINT", 130],
    ["SIGTERM", 143],
    ["SIGHUP", 129],
  ] as const)
    process.on(signal, () => {
      interrupted = true;
      void clean().then(() => process.exit(code));
    });
  const failures: string[] = [];
  try {
    for (const name of names.length > 0 ? names : known) {
      const from = Date.now();
      try {
        await verify(name, temporary);
        console.log(
          `\n✓ ${name}: verified in ${Math.round((Date.now() - from) / 1000)}s`,
        );
      } catch (error) {
        // After a signal, the failing child is expected; the handler above exits.
        if (interrupted) await new Promise(() => {});
        failures.push(error instanceof Error ? error.message : String(error));
      } finally {
        await stopAll();
      }
    }
  } finally {
    if (!interrupted) await clean();
  }
  for (const failure of failures) console.error(`\n✖ ${failure}`);
  console.log(`\nTook ${Math.round((Date.now() - started) / 1000)}s`);
  return failures.length > 0 ? 1 : 0;
}

if (import.meta.main) process.exit(await main());
