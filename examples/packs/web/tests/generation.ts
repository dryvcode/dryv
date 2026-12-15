/**
 * Checks of generation itself, run after the fixture project has been generated once:
 * actions are repeatable, output is deterministic, and unsupported meaning fails by name.
 */
import {
  cpSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const project = resolve(process.argv[2] ?? ".");
const cli = resolve(import.meta.dir, "../../../../source/cli/bin/dryv.ts");
const api = process.env.DRYV_API_URL ?? "http://127.0.0.1:8750";
const temporary: string[] = [];

function dryv(cwd: string, ...args: string[]) {
  const result = Bun.spawnSync(["bun", cli, ...args], { cwd });
  return {
    code: result.exitCode,
    output: `${result.stdout.toString()}${result.stderr.toString()}`,
  };
}

function expect(condition: boolean, message: string, detail = ""): void {
  if (!condition) throw new Error(`${message}\n${detail}`);
  console.log(`ok: ${message}`);
}

function tree(directory: string): string {
  return (readdirSync(directory, { recursive: true }) as string[])
    .filter((name) => statSync(join(directory, name)).isFile())
    .sort()
    .map((name) => `== ${name}\n${readFileSync(join(directory, name), "utf8")}`)
    .join("\n");
}

function clean(): string {
  const copy = mkdtempSync(join(tmpdir(), "dryv-web-clean-"));
  temporary.push(copy);
  for (const name of [
    "dryv.yaml",
    "dryv.ir.yaml",
    "tsconfig.json",
    "package.json",
    ".gitignore",
    "packs",
    "browser.ts",
    "web.test.ts",
  ])
    cpSync(join(project, name), join(copy, name), { recursive: true });
  Bun.spawnSync(["git", "init", "-q"], { cwd: copy });
  Bun.spawnSync(["git", "add", "-A"], { cwd: copy });
  // The type check includes handwritten files, so they need their packages first.
  Bun.spawnSync(["bun", "install", "--silent"], { cwd: copy });
  dryv(copy, "trust", "--root", copy, "--yes");
  return copy;
}

function generate(cwd: string) {
  return dryv(cwd, "generate", "--yes", "--api", api);
}

try {
  const check = dryv(project, "generate", "--check", "--api", api);
  expect(check.code === 0, "generate --check reports no changes", check.output);

  const manifest = readFileSync(join(project, "package.json"), "utf8");
  const lock = readFileSync(join(project, "bun.lock"), "utf8");
  const again = generate(project);
  expect(again.code === 0, "a second generate succeeds", again.output);
  expect(
    again.output.includes("install (web)") &&
      again.output.includes("typecheck (web)"),
    "the final actions ran",
    again.output,
  );
  expect(
    manifest === readFileSync(join(project, "package.json"), "utf8") &&
      lock === readFileSync(join(project, "bun.lock"), "utf8"),
    "installing again changes neither package.json nor bun.lock",
  );

  const [first, second] = [clean(), clean()];
  for (const copy of [first, second]) {
    const run = generate(copy);
    expect(run.code === 0, "generation in a clean directory", run.output);
  }
  expect(
    tree(join(first, "_generated")) === tree(join(second, "_generated")),
    "two clean directories get byte-identical output",
  );

  expect(
    !/from "\.\.\//.test(tree(join(first, "_generated"))),
    "no parent-relative imports are emitted",
  );

  const unsupported = clean();
  const ir = join(unsupported, "dryv.ir.yaml");
  writeFileSync(
    ir,
    readFileSync(ir, "utf8").replace(
      "  enums:\n",
      '  unions:\n    shop.Lookup:\n      group: { $ref: "#/groups/shop" }\n      discriminant: by\n      members:\n        id: { kind: primitive, name: string }\n        count: { kind: primitive, name: number }\n  enums:\n',
    ),
  );
  // `not` has no simple form, so an invariant using it cannot be generated.
  writeFileSync(
    ir,
    readFileSync(ir, "utf8").replace(
      "\nschemas:\n",
      `
  shop.Negated:
    group: { $ref: "#/groups/shop" }
    value:
      operator: not
      value: { operator: greater-than, left: { context: value, path: [a] }, right: { value: 0 } }
schemas:
  shop.Negative:
    group: { $ref: "#/groups/shop" }
    fields:
      a: { kind: property, $ref: "#/properties/primitives/shop.Quantity" }
    invariants:
      - { name: notPositive, rule: { $ref: "#/expressions/shop.Negated" } }
`,
    ),
  );
  const failed = generate(unsupported);
  expect(
    failed.code !== 0 &&
      failed.output.includes('web pack cannot generate property "shop.Lookup"'),
    "an unsupported property fails generation and is named",
    failed.output,
  );
  expect(
    failed.output.includes('schema "shop.Negative": invariant "notPositive"'),
    "an invariant without a simple form fails generation and is named",
    failed.output,
  );
} finally {
  for (const copy of temporary) rmSync(copy, { recursive: true, force: true });
}
