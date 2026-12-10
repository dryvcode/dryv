import { afterEach, expect, test } from "bun:test";
import { cpSync, mkdirSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";

import {
  loadPackCatalog,
  resolvePacksRepo,
} from "#root/src/resources/catalog.js";

import { temporaryDirectories } from "#root/tests/support/workspace.ts";

const temporary = temporaryDirectories();
const tmp = temporary.create;
afterEach(temporary.cleanup);
function packsCheckout(): string {
  const root = tmp();
  const pack = path.join(root, "packs", "inject", "backend", "nestjs");
  mkdirSync(pack, { recursive: true });
  writeFileSync(
    path.join(pack, "dryv.pack.yaml"),
    "version: dryv.pack/v1alpha1\nkey: inject.backend.nestjs\ninfo:\n  title: NestJS\n  version: 0.1.0\n",
  );
  return root;
}

test("the pack catalogue is found at the project root, never as packs/packs, whatever the shell directory", async () => {
  const repo = packsCheckout();
  const original = process.cwd();
  try {
    for (const cwd of [os.tmpdir(), repo, path.join(repo, "packs")]) {
      process.chdir(cwd);
      expect(await resolvePacksRepo(repo, {})).toBe(repo);
    }
  } finally {
    process.chdir(original);
  }
  const entries = await loadPackCatalog(undefined, repo);
  expect(entries.map((entry) => entry.id)).toEqual(["inject/backend/nestjs"]);
  expect(entries[0]).not.toHaveProperty("ref");
});

test("a project next to a packs checkout finds the sibling", async () => {
  const parent = tmp();
  mkdirSync(path.join(parent, "project"));
  cpSync(packsCheckout(), path.join(parent, "packs"), { recursive: true });
  expect(await resolvePacksRepo(path.join(parent, "project"), {})).toBe(
    path.join(parent, "packs"),
  );
});

test("a packs checkout further up is not picked up, and the error lists where it looked", async () => {
  const grandparent = packsCheckout();
  const project = path.join(grandparent, "work", "project");
  mkdirSync(project, { recursive: true });
  const error = await resolvePacksRepo(project, {}).catch((e: Error) => e);
  expect(error).toBeInstanceOf(Error);
  const message = (error as Error).message;
  expect(message).toContain("DRYV_PACKS_REPO");
  expect(message).toContain(project);
  expect(message).toContain(path.join(grandparent, "work", "packs"));
});

test("DRYV_PACKS_REPO wins and a bad value is an error", async () => {
  const repo = packsCheckout();
  expect(await resolvePacksRepo(tmp(), { DRYV_PACKS_REPO: repo })).toBe(repo);
  await expect(
    resolvePacksRepo(repo, { DRYV_PACKS_REPO: tmp() }),
  ).rejects.toThrow("is not a packs checkout");
  await expect(resolvePacksRepo(tmp(), {})).rejects.toThrow("DRYV_PACKS_REPO");
});
