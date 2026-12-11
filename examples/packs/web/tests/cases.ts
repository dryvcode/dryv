/**
 * The accept and reject cases shared with the backend pack (`examples/packs/cases.json`): generate
 * this pack from the backend fixture's contract and parse every case with the generated schemas.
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

const project = resolve(process.argv[2] ?? ".");
const packs = resolve(import.meta.dir, "../..");
const cli = resolve(packs, "../../source/cli/bin/dryv.ts");
const api = process.env.DRYV_API_URL ?? "http://127.0.0.1:8750";
const copy = mkdtempSync(join(tmpdir(), "dryv-web-cases-"));

interface Contract {
  operations: Record<
    string,
    {
      facets: {
        http?: { inputs: { source: { kind: string; name?: string } }[] };
      };
    }
  >;
}

function run(command: string[]): void {
  const result = Bun.spawnSync(command, {
    cwd: copy,
    env: { ...process.env, WEB_PACK_CASES: join(packs, "cases.json") },
  });
  if (result.exitCode !== 0)
    throw new Error(`${result.stdout.toString()}${result.stderr.toString()}`);
  console.log(result.stdout.toString().trimEnd().split("\n").at(-1));
}

const parse = `import { readFileSync } from "node:fs";
import * as schemas from "#root/_generated/web/schemas/index.ts";

const { cases } = JSON.parse(readFileSync(process.env.WEB_PACK_CASES!, "utf8"));
const all = schemas as unknown as Record<string, { safeParse(value: unknown): { success: boolean } }>;
const different = cases.filter(
  (item: { schema: string; input: unknown; valid: boolean }) =>
    all[item.schema + "Schema"]!.safeParse(item.input).success !== item.valid,
);
for (const item of different) console.error(item.schema + ": " + item.name + " should be " + (item.valid ? "accepted" : "rejected"));
if (different.length > 0 || cases.length === 0) process.exit(1);
console.log("ok: " + cases.length + " shared cases give the expected result");
`;

try {
  for (const name of [
    "dryv.yaml",
    "tsconfig.json",
    "package.json",
    ".gitignore",
    "packs",
  ])
    cpSync(join(project, name), join(copy, name), { recursive: true });

  const contract = JSON.parse(
    readFileSync(join(packs, "backend/tests/fixture/dryv.ir.yaml"), "utf8"),
  ) as Contract;
  // Browser code cannot set cookies, so this pack refuses them. The cases only concern schemas.
  for (const operation of Object.values(contract.operations))
    for (const input of operation.facets.http?.inputs ?? [])
      if (input.source.kind === "cookie") input.source.kind = "query";
  writeFileSync(join(copy, "dryv.ir.yaml"), JSON.stringify(contract));
  writeFileSync(join(copy, "cases-run.ts"), parse);

  run(["git", "init", "-q"]);
  run(["bun", "install", "--silent"]);
  run(["bun", cli, "trust", "--root", copy, "--yes"]);
  run(["bun", cli, "generate", "--yes", "--api", api]);
  run(["bun", "cases-run.ts"]);
} finally {
  rmSync(copy, { recursive: true, force: true });
}
