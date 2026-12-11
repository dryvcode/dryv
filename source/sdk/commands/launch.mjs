// Plain JavaScript lets an older installed runtime select a supported one before parsing TypeScript.
// @ts-check
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
/** @typedef {"bun" | "node" | "deno"} Runtime */
/** @type {Record<Runtime, number[]>} */
const minimums = { bun: [1, 4, 2], node: [22, 18, 0], deno: [2, 5, 6] };

/** @param {Runtime} runtime @param {string} version */
export function supportedRuntime(runtime, version) {
  const match = version.match(/(\d+)\.(\d+)\.(\d+)/);
  const minimum = minimums[runtime];
  if (!match || !minimum) return false;
  const parts = match.slice(1).map(Number);
  return (
    parts[0] > minimum[0] ||
    (parts[0] === minimum[0] &&
      (parts[1] > minimum[1] ||
        (parts[1] === minimum[1] && parts[2] >= minimum[2])))
  );
}

/** @param {string[]} args @param {NodeJS.ProcessEnv} environment @param {string} checkout */
export function launch(args, environment = process.env, checkout = root) {
  let entry = "orchestrate";
  if (args[0] === "--entry") {
    entry = args[1];
    args = args.slice(2);
  }
  /** @type {Record<string, string>} */
  const entries = {
    orchestrate: "source/sdk/commands/orchestrate.ts",
    dev: "source/sdk/commands/dev.ts",
    source: "source/sdk/commands/source.ts",
    release: "source/sdk/commands/release.ts",
    example: "source/sdk/commands/example.ts",
    cli: "source/cli/dist/bin/dryv.js",
  };
  if (!Object.hasOwn(entries, entry))
    throw new Error(`Unknown launcher entry: ${entry}`);
  const setup = entry === "orchestrate" && args[0] === "setup";
  const portable = setup || entry === "cli";
  const explicitIndex = setup ? args.lastIndexOf("--runtime") : -1;
  const explicit =
    explicitIndex >= 0 ? args[explicitIndex + 1] : environment.DRYV_RUNTIME;
  if (explicitIndex >= 0 && !explicit)
    throw new Error("--runtime requires node, bun or deno");
  if (explicit && !Object.hasOwn(minimums, explicit))
    throw new Error(`Unknown runtime: ${explicit}`);
  /** @type {Runtime | undefined} */
  let cached;
  try {
    /** @type {unknown} */
    const value = JSON.parse(
      readFileSync(join(checkout, ".dryv/setup.json"), "utf8"),
    );
    if (
      typeof value === "object" &&
      value !== null &&
      "runtime" in value &&
      typeof value.runtime === "string" &&
      Object.hasOwn(minimums, value.runtime)
    )
      cached = /** @type {Runtime} */ (value.runtime);
  } catch (error) {
    if (!(error instanceof Error && "code" in error && error.code === "ENOENT"))
      console.error(`Ignoring unreadable setup cache: ${String(error)}`);
  }
  const candidates = explicit
    ? [explicit]
    : portable
      ? [...new Set([...(cached ? [cached] : []), "bun", "node", "deno"])]
      : ["bun"];
  let selected;
  for (const runtime of candidates) {
    const result = spawnSync(runtime, ["--version"], {
      encoding: "utf8",
      env: environment,
    });
    if (
      result.status === 0 &&
      supportedRuntime(/** @type {Runtime} */ (runtime), result.stdout)
    ) {
      if (setup && runtime === "node") {
        const npm = spawnSync("npm", ["--version"], {
          encoding: "utf8",
          env: environment,
        });
        const match = npm.stdout?.trim().match(/^(\d+)\.(\d+)\.(\d+)/);
        if (
          npm.status !== 0 ||
          !match ||
          !(
            Number(match[1]) > 10 ||
            (Number(match[1]) === 10 &&
              (Number(match[2]) > 9 ||
                (Number(match[2]) === 9 && Number(match[3]) >= 3)))
          )
        )
          continue;
      }
      selected = runtime;
      break;
    }
  }
  if (!selected)
    throw new Error(
      portable
        ? `No supported ${explicit || "JavaScript"} runtime available. Requires Node >=22.18.0 (setup also needs npm >=10.9.3), Bun >=1.4.2 or Deno >=2.5.6.`
        : `${entry} ${args[0] || ""} requires Bun >=1.4.2 for Bun APIs or bun:test. Setup and the built CLI also support Node and Deno.`,
    );
  if (!portable && selected !== "bun") {
    throw new Error(
      `${entry} ${args[0] || ""} uses Bun APIs or bun:test and requires Bun >=1.4.2 (Python contributor tasks also use uv). Setup and the built CLI support Node, Bun and Deno. Use DRYV_RUNTIME=bun for contributor commands.`,
    );
  }
  const command =
    entry === "cli" && selected === "bun"
      ? "source/cli/bin/dryv.ts"
      : entries[entry];
  const child = spawnSync(
    selected,
    [
      ...(selected === "deno" ? ["run", "-A"] : []),
      join(checkout, command),
      ...args,
    ],
    { cwd: checkout, env: environment, stdio: "inherit" },
  );
  if (child.error) throw child.error;
  if (child.signal) {
    process.kill(process.pid, child.signal);
    return 1;
  }
  return child.status ?? 1;
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  try {
    process.exitCode = launch(process.argv.slice(2));
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}
