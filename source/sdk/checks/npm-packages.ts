/** Pack publishable workspaces and install the exact tarballs with npm outside the checkout. */
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const root = resolve(import.meta.dir, "../../..");
const selected = process.argv[2];
if (selected !== "author" && selected !== "compiler") {
  throw new Error(
    "Usage: bun source/sdk/checks/npm-packages.ts <author|compiler> <output-directory>",
  );
}
const output = process.argv[3];
if (!output) throw new Error("An output directory is required");
const destination = resolve(output);
mkdirSync(destination, { recursive: true });

function run(args: string[], cwd: string): void {
  const result = Bun.spawnSync(args, {
    cwd,
    stdout: "inherit",
    stderr: "inherit",
  });
  if (result.exitCode !== 0)
    throw new Error(`${args.join(" ")} failed (${result.exitCode})`);
}

const names = selected === "compiler" ? ["author", "compiler"] : ["author"];
const tarballs = names.map((name) => {
  const filename = `${name}.tgz`;
  run(
    [
      "bun",
      "pm",
      "pack",
      "--ignore-scripts",
      "--quiet",
      "--filename",
      join(destination, filename),
    ],
    join(root, "source/plugins/authoring/typescript", name),
  );
  return join(destination, filename);
});
const consumer = mkdtempSync(join(tmpdir(), "dryv-npm-consumer-"));
try {
  writeFileSync(
    join(consumer, "package.json"),
    JSON.stringify({ private: true, type: "module" }),
  );
  // Both local tarballs are explicit, so no published author/compiler can hide a packaging failure.
  run(
    [
      "npm",
      "install",
      "--offline",
      "--ignore-scripts",
      "--no-audit",
      "--no-fund",
      ...tarballs,
    ],
    consumer,
  );
  run(
    [
      "node",
      "--input-type=module",
      "-e",
      [
        'import { dryv } from "@dryvcode/author";',
        'if (typeof dryv.group !== "function") throw new Error("Missing installed author export");',
      ].join("\n"),
    ],
    consumer,
  );
  if (selected === "compiler") {
    run([join(consumer, "node_modules/.bin/dryv-ts"), "--version"], consumer);
    const entrypoint = join(consumer, "author.ts");
    writeFileSync(
      entrypoint,
      'import { dryv } from "@dryvcode/author";\nexport default dryv.app({ name: "package-check" });\n',
    );
    run(
      [join(consumer, "node_modules/.bin/dryv-ts"), "compile", entrypoint],
      consumer,
    );
  }
} finally {
  rmSync(consumer, { recursive: true, force: true });
}
