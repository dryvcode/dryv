/**
 * The `dryv` command-line client that the pack, example and journey checks drive.
 *
 * By default it is the starter CLI in this repository (`source/cli`), run with Bun. To use another client:
 *
 *   DRYV_CLI=/path/to/dryv.ts       a TypeScript entry point, run with Bun
 *   DRYV_CLI=/path/to/dryv          an executable
 *
 * The starter CLI talks only to the Dryv Engine; it needs no key, login or Platform service.
 */
import { existsSync } from "node:fs";
import { resolve } from "node:path";

const STARTER_CLI = resolve(
  import.meta.dir,
  "..",
  "..",
  "..",
  "source",
  "cli",
  "bin",
  "dryv.ts",
);

export function cliCommand(env: NodeJS.ProcessEnv = process.env): string[] {
  const configured = env.DRYV_CLI?.trim();
  if (configured) {
    const path = resolve(configured);
    return /\.(ts|js|mjs)$/.test(path) ? ["bun", path] : [path];
  }
  if (existsSync(STARTER_CLI)) return ["bun", STARTER_CLI];
  throw new Error(
    `The starter CLI was not found at ${STARTER_CLI}. Run \`bun run setup\`, or set DRYV_CLI to another client's entry point.`,
  );
}

export function cliAvailable(env: NodeJS.ProcessEnv = process.env): boolean {
  try {
    cliCommand(env);
    return true;
  } catch {
    return false;
  }
}

/**
 * Exit 0 with a clear message when no CLI is available. Set DRYV_REQUIRE_CLI=1 to turn the skip into a
 * failure.
 */
export function skipWithoutCli(
  what: string,
  env: NodeJS.ProcessEnv = process.env,
): void {
  if (cliAvailable(env)) return;
  const required = env.DRYV_REQUIRE_CLI === "1";
  console.log(
    `${required ? "✖" : "-"} ${what}: skipped, no dryv CLI found. Run \`bun run setup\` or set DRYV_CLI to a CLI entry point.`,
  );
  process.exit(required ? 1 : 0);
}
