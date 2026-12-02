#!/usr/bin/env bun
/**
 * Tag and publish a Dryv release. Every released artifact gets a tag, a GitHub Release and (for Docker) a new image.
 *
 *   bun scripts/release.ts 0.1.0            # check everything and print the plan (changes nothing)
 *   bun scripts/release.ts 0.1.0 --push     # create the tags and push them (publishes!)
 *
 * Run it on an up-to-date, clean `main` after the release PR is merged. Tags are pushed at most three at a
 * time, because GitHub starts no workflows when more than three tags arrive in one push.
 *
 *   author-ts, author-py, engine      npm / PyPI / ghcr.io image
 *   compiler-ts, compiler-py          npm / PyPI
 *
 * The CLI, the VS Code extension and the site ship with the Dryv Platform and are released from there.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dir, "..");
const version = process.argv[2];
const push = process.argv.includes("--push");
if (!version || !/^\d+\.\d+\.\d+$/.test(version)) {
  console.error("usage: bun scripts/release.ts <x.y.z> [--push]");
  process.exit(2);
}

const run = (...cmd: string[]) => {
  const result = Bun.spawnSync(cmd, { cwd: root });
  if (result.exitCode !== 0)
    throw new Error(`${cmd.join(" ")}: ${result.stderr.toString().trim()}`);
  return result.stdout.toString().trim();
};

const json = (file: string) =>
  (JSON.parse(readFileSync(resolve(root, file), "utf8")) as { version: string })
    .version;
const toml = (file: string) =>
  readFileSync(resolve(root, file), "utf8").match(/^version = "([^"]+)"/m)?.[1];

const versions: [string, string | undefined][] = [
  [
    "@dryvcode/author",
    json("source/plugins/authoring/typescript/author/package.json"),
  ],
  [
    "@dryvcode/compiler",
    json("source/plugins/authoring/typescript/compiler/package.json"),
  ],
  [
    "dryv-author",
    toml("source/plugins/authoring/python/author/pyproject.toml"),
  ],
  [
    "dryv-compiler",
    toml("source/plugins/authoring/python/compiler/pyproject.toml"),
  ],
  ["dryv (engine)", toml("source/engine/python/engine/pyproject.toml")],
  ["dryv-api", toml("source/engine/python/api/pyproject.toml")],
];

const problems: string[] = [];
for (const [name, found] of versions)
  if (found !== version)
    problems.push(`${name} is ${found}, expected ${version}`);
if (run("git", "branch", "--show-current") !== "main")
  problems.push("not on main");
if (run("git", "status", "--porcelain") !== "")
  problems.push("working tree is not clean");
run("git", "fetch", "origin", "main", "--tags");
if (run("git", "rev-parse", "HEAD") !== run("git", "rev-parse", "origin/main"))
  problems.push("main is not up to date with origin/main");

const batches: string[][] = [
  [`author-ts-v${version}`, `author-py-v${version}`, `engine-v${version}`],
  [`compiler-ts-v${version}`, `compiler-py-v${version}`],
];
const existing = new Set(run("git", "tag", "--list").split("\n"));
for (const tag of batches.flat())
  if (existing.has(tag)) problems.push(`tag ${tag} already exists`);

console.log(`Release ${version}`);
batches.forEach((batch, i) => {
  console.log(`  push ${i + 1}: ${batch.join("  ")}`);
});
if (problems.length > 0) {
  console.error(`\nNot ready:\n${problems.map((p) => `  - ${p}`).join("\n")}`);
  process.exit(1);
}
if (!push) {
  console.log("\nAll checks pass. Run again with --push to tag and publish.");
  process.exit(0);
}
for (const batch of batches) {
  for (const tag of batch) run("git", "tag", tag);
  run("git", "push", "origin", ...batch);
  console.log(`pushed ${batch.join(", ")}`);
  await Bun.sleep(20_000); // let the workflows start before the next batch
}
console.log(
  "Done. Watch the Release packages and engine image workflows, then check the GitHub Releases.",
);
