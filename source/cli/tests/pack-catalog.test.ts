import { expect, test } from "bun:test";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import YAML from "yaml";

import {
  catalogEntry,
  loadPackCatalog,
  searchPackCatalog,
} from "#root/src/resources/catalog.js";
import {
  applyConfigChange,
  parsePackSelection,
  planInit,
  planPackAdd,
  planPackRemove,
  planPackUpdate,
} from "#root/src/workspace/configure.js";

async function catalogFixture(): Promise<string> {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-catalog-"));
  const pack = path.join(root, "packs", "inject", "backend", "nestjs");
  await mkdir(pack, { recursive: true });
  await writeFile(
    path.join(pack, "dryv.pack.yaml"),
    `version: dryv.pack/v1alpha1
key: inject.backend.nestjs
layout: inject
info:
  title: NestJS Backend
  version: 0.1.0
  description: Generates a NestJS backend.
  purpose: backend
  summary: NestJS controllers and modules.
  languages: [typescript]
  frameworks: [nestjs]
  tags: [api, server]
`,
    "utf8",
  );
  return root;
}

test("catalog projection is derived from pack manifests", async () => {
  const root = await catalogFixture();
  try {
    const entries = await loadPackCatalog(root);
    expect(entries).toHaveLength(1);
    expect(entries[0]).toMatchObject({
      id: "inject/backend/nestjs",
      key: "inject.backend.nestjs",
      title: "NestJS Backend",
      purpose: "backend",
      languages: ["typescript"],
      frameworks: ["nestjs"],
    });
    expect(
      searchPackCatalog(entries, "nestjs api").map((entry) => entry.id),
    ).toEqual(["inject/backend/nestjs"]);
    expect(catalogEntry(entries, "inject.backend.nestjs").id).toBe(
      "inject/backend/nestjs",
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("pack add remove and update edit explicit dryv.yaml fields", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-pack-edit-"));
  try {
    await applyConfigChange(
      await planInit({
        root,
        author: "ir",
        authorPath: "dryv.ir.yaml",
        packSourcePath: "packs",
        destination: "generated",
        packs: [parsePackSelection("existing=existing-pack")],
      }),
    );
    const add = await planPackAdd({
      root,
      activation: "server",
      packPath: "inject/backend/nestjs",
      destination: "apps/backend",
      sourceName: "official",
      repository: "https://github.com/dryvcode/packs",
      ref: "develop",
      sourceRoot: "packs",
    });
    await applyConfigChange(add, true);
    let document = YAML.parse(add.content) as Record<string, unknown>;
    expect(document.sources).toMatchObject({
      packs: {
        official: {
          repository: "https://github.com/dryvcode/packs",
          ref: "develop",
          root: "packs",
        },
      },
    });
    expect(document.packs).toMatchObject({
      server: {
        source: {
          $ref: "#/sources/packs/official",
          path: "inject/backend/nestjs",
        },
        destination: { $ref: "#/destinations/server" },
      },
    });

    const update = await planPackUpdate(root, "official", "main");
    document = YAML.parse(update.content) as Record<string, unknown>;
    expect(document.sources).toMatchObject({
      packs: { official: { ref: "main" } },
    });

    const remove = await planPackRemove(root, "server");
    document = YAML.parse(remove.content) as Record<string, unknown>;
    expect((document.packs as Record<string, unknown>).server).toBeUndefined();
    expect(
      (document.destinations as Record<string, unknown>).server,
    ).toBeUndefined();
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("adding a pack preserves an existing remote pin and source root", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-pack-pin-"));
  const options = {
    root,
    activation: "first",
    packPath: "inject/backend/nestjs",
    destination: "out/first",
    sourceName: "official",
    repository: "https://github.com/dryvcode/packs",
    ref: "commit-pinned",
    sourceRoot: "custom/packs",
  };
  try {
    await applyConfigChange(
      await planInit({
        root,
        author: "ir",
        authorPath: "dryv.ir.yaml",
        packSourcePath: "packs",
        destination: "generated",
        packs: [parsePackSelection("existing=existing-pack")],
      }),
    );
    await applyConfigChange(await planPackAdd(options), true);
    const second = await planPackAdd({
      ...options,
      activation: "second",
      destination: "out/second",
      ref: "develop",
      sourceRoot: "packs",
    });
    const document = YAML.parse(second.content) as {
      sources: { packs: { official: { ref: string; root: string } } };
    };
    expect(document.sources.packs.official).toMatchObject({
      ref: "commit-pinned",
      root: "custom/packs",
    });
    await expect(
      planPackAdd({ ...options, repository: "https://example.test/other" }),
    ).rejects.toThrow("different source");
    await expect(planPackAdd(options)).rejects.toThrow("already exists");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
