import { expect, test } from "bun:test";
import { existsSync, readdirSync } from "node:fs";
import { join, resolve } from "node:path";

const root = resolve(import.meta.dir, "..");
function directories(path: string): string[] {
  return readdirSync(path, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name)
    .sort();
}
function manifests(path: string): string[] {
  return readdirSync(path, { withFileTypes: true }).flatMap((entry) => {
    if (["node_modules", ".venv", "__pycache__"].includes(entry.name))
      return [];
    const file = join(path, entry.name);
    return entry.isDirectory()
      ? manifests(file)
      : entry.name === "dryv.pack.yaml"
        ? [file]
        : [];
  });
}
test("public examples have exactly three packs and two projects", () => {
  const examples = join(root, "examples");
  expect(directories(join(examples, "packs"))).toEqual([
    "fastapi-backend",
    "postgresql",
    "zod",
  ]);
  expect(directories(join(examples, "projects"))).toEqual([
    "coordinated",
    "quickstart",
  ]);
  expect(manifests(examples).sort()).toEqual(
    ["fastapi-backend", "postgresql", "zod"]
      .map((name) => join(examples, "packs", name, "dryv.pack.yaml"))
      .sort(),
  );
  expect(existsSync(join(root, "sdk/_examples"))).toBe(false);
  expect(existsSync(join(examples, "proofs"))).toBe(false);
});
