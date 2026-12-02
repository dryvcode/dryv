/**
 * The `dryv` command-line client that the pack, example and journey checks drive.
 *
 * The CLI is not part of this repository (it ships with the Dryv Platform), so the checks need one:
 *
 *   DRYV_CLI=/path/to/dryv.ts       a TypeScript entry point, run with Bun
 *   DRYV_CLI=/path/to/dryv          an executable
 *   (unset)                         a `dryv` executable on PATH
 *
 * The engine, the authoring SDKs and the template servers do not need it; only the checks that run
 * `dryv trust|build|generate|plan|status` do. Everything else in this repository works without it.
 */
import { resolve } from "node:path";

export function cliCommand(env: NodeJS.ProcessEnv = process.env): string[] {
  const configured = env.DRYV_CLI?.trim();
  if (configured) {
    const path = resolve(configured);
    return /\.(ts|js|mjs)$/.test(path) ? ["bun", path] : [path];
  }
  const onPath = Bun.which("dryv");
  if (onPath) return [onPath];
  throw new Error(
    "No dryv CLI found. This check drives the `dryv` client, which is not in this repository. " +
      "Set DRYV_CLI to its entry point (for example the Platform's source/apps/cli/bin/dryv.ts) " +
      "or put a `dryv` executable on PATH.",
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
 * Exit 0 with a clear message when no CLI is available, so contributors without one still get a green
 * run of everything else. Set DRYV_REQUIRE_CLI=1 (for example on a runner that is meant to have a CLI)
 * to turn the skip into a failure.
 */
export function skipWithoutCli(
  what: string,
  env: NodeJS.ProcessEnv = process.env,
): void {
  if (cliAvailable(env)) return;
  const required = env.DRYV_REQUIRE_CLI === "1";
  console.log(
    `${required ? "✖" : "-"} ${what}: skipped, no dryv CLI found. Set DRYV_CLI to a CLI entry point (or put \`dryv\` on PATH) to run it.`,
  );
  process.exit(required ? 1 : 0);
}
