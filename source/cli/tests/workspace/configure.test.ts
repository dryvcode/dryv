import { expect, test } from "bun:test";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import YAML from "yaml";

import {
  applyConfigChange,
  buildInitialUsage,
  parsePackSelection,
  planConfigure,
  planInit,
} from "#root/src/workspace/configure.js";

async function fixture(): Promise<string> {
  return await mkdtemp(path.join(os.tmpdir(), "dryv-configure-"));
}

test("init builds an explicit normal dryv.yaml usage document", () => {
  const content = buildInitialUsage({
    root: "/unused",
    author: "typescript",
    authorPath: "dryv/contracts/index.ts",
    packSourcePath: "packs",
    destination: "src/generated",
    packs: [
      { key: "server", path: "unit/backend/nestjs" },
      { key: "entities", path: "inject/backend/typeorm" },
    ],
  });
  const document = YAML.parse(content) as Record<string, unknown>;

  expect(document.version).toBe("dryv/v1alpha1");
  expect(document.sources).toMatchObject({
    authoring: {
      main: {
        type: "typescript",
        path: "dryv/contracts",
        entrypoint: "index.ts",
      },
    },
    packs: { local: { path: "packs" } },
  });
  expect(document.destinations).toMatchObject({
    ir: { main: { path: "dryv/ir" } },
  });
  expect(document.authoring).toEqual({
    source: { $ref: "#/sources/authoring/main" },
    destination: { $ref: "#/destinations/ir/main" },
  });
  expect(document.packs).toMatchObject({
    server: {
      source: {
        $ref: "#/sources/packs/local",
        path: "unit/backend/nestjs",
      },
      destination: { $ref: "#/destinations/server" },
    },
  });
});

test("init refuses existing dryv.yaml unless the caller explicitly applies over it", async () => {
  const root = await fixture();
  try {
    const first = await planInit({
      root,
      author: "ir",
      authorPath: "dryv.ir.yaml",
      packSourcePath: "packs",
      destination: "generated",
      packs: [parsePackSelection("server=nestjs")],
    });
    expect(first.exists).toBe(false);
    await applyConfigChange(first);

    const second = await planInit({
      root,
      author: "ir",
      authorPath: "dryv.ir.yaml",
      packSourcePath: "packs",
      destination: "generated",
      packs: [parsePackSelection("server=nestjs")],
    });
    expect(second.exists).toBe(true);
    await expect(applyConfigChange(second)).rejects.toThrow(
      "dryv.yaml already exists",
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("configure writes deterministic build setting edits", async () => {
  const root = await fixture();
  try {
    const init = await planInit({
      root,
      author: "ir",
      authorPath: "dryv.ir.yaml",
      packSourcePath: "packs",
      destination: "generated",
      packs: [parsePackSelection("server=nestjs")],
    });
    await applyConfigChange(init);

    const change = await planConfigure({
      root,
      defaultAction: "plan",
      cache: "disabled",
    });
    await applyConfigChange(change, true);
    const document = YAML.parse(
      await readFile(path.join(root, "dryv.yaml"), "utf8"),
    ) as Record<string, unknown>;
    expect(document.build).toEqual({
      cache: "disabled",
      default_action: "plan",
    });
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("pack selections use explicit keys and portable paths", () => {
  expect(parsePackSelection("server=unit/backend/nestjs")).toEqual({
    key: "server",
    path: "unit/backend/nestjs",
  });
  expect(parsePackSelection("nestjs")).toEqual({
    key: "nestjs",
    path: "nestjs",
  });
  expect(() => parsePackSelection("Server=nestjs")).toThrow("Dryv keys");
  expect(() => parsePackSelection("server=../secret")).toThrow("portable");
});
