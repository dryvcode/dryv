import { expect, test } from "bun:test";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { TESTS_ROOT } from "#root/tests/support/paths.ts";

const cliRoot = path.resolve(TESTS_ROOT, "..");
function sourceFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(directory, entry.name);
    return entry.isDirectory() ? sourceFiles(full) : [full];
  });
}

test("the CLI source has no Platform client, login or Engine key code", () => {
  const forbidden =
    /keyring|api\.dryvcode\.com|DRYV_PLATFORM_URL|DRYV_API_KEY|platform-auth|api\.auth|Bearer /;
  const offenders = [
    ...sourceFiles(path.join(cliRoot, "src")),
    ...sourceFiles(path.join(cliRoot, "shared")),
  ]
    .filter((file) => forbidden.test(readFileSync(file, "utf8")))
    .map((file) => path.relative(cliRoot, file));
  expect(offenders).toEqual([]);
});
