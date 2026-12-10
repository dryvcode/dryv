import { expect, test } from "bun:test";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { TextWriter, Uint8ArrayReader, ZipReader } from "@zip.js/zip.js";

import {
  createResolvedPackBundle,
  RESOURCE_BUNDLE_MANIFEST_PATH,
  RESOURCE_BUNDLE_MEDIA_TYPE,
  RESOURCE_BUNDLE_VERSION,
} from "#root/src/resources/bundle.js";
import {
  LocalPackSource,
  PackResolveRequest,
} from "#root/src/resources/contracts.js";
import { PackResourceResolver } from "#root/src/resources/resolver.js";

async function fixture(): Promise<string> {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-bundle-"));
  await mkdir(path.join(root, "packs", "backend", "templates"), {
    recursive: true,
  });
  await writeFile(
    path.join(root, "packs", "backend", "dryv.pack.yaml"),
    "version: dryv.pack/v1alpha1\nkey: backend\n",
  );
  await writeFile(
    path.join(root, "packs", "backend", "templates", "dto.hbs"),
    "export interface {{name}} {}\n",
  );
  return root;
}

test("resolved local pack becomes a self-describing ZIP resource bundle", async () => {
  const root = await fixture();
  try {
    const resolved = await new PackResourceResolver(root).resolve(
      new PackResolveRequest(
        "request-1",
        "backend",
        new LocalPackSource("packs/backend"),
      ),
    );
    const bundle = await createResolvedPackBundle(resolved);

    expect(bundle.mediaType).toBe(RESOURCE_BUNDLE_MEDIA_TYPE);
    expect(bundle.manifest.version).toBe(RESOURCE_BUNDLE_VERSION);
    expect(bundle.manifest.requestId).toBe("request-1");
    expect(bundle.manifest.pack).toBe("backend");
    expect(bundle.manifest.contentDigest).toBe(resolved.contentDigest);

    const reader = new ZipReader(new Uint8ArrayReader(bundle.toUint8Array()), {
      useWebWorkers: false,
    });
    try {
      const entries = await reader.getEntries();
      expect(entries.map((entry) => entry.filename)).toEqual([
        RESOURCE_BUNDLE_MANIFEST_PATH,
        "files/dryv.pack.yaml",
        "files/templates/dto.hbs",
      ]);

      const manifestEntry = entries.find(
        (entry) => entry.filename === RESOURCE_BUNDLE_MANIFEST_PATH,
      );
      expect(manifestEntry).toBeDefined();
      if (manifestEntry === undefined)
        throw new Error("resource bundle manifest entry is missing");
      if (!("getData" in manifestEntry))
        throw new Error("resource bundle manifest entry must be a file");
      const manifestText = await manifestEntry.getData(new TextWriter());
      const manifest = JSON.parse(manifestText) as unknown;
      expect(typeof manifest).toBe("object");
      expect(manifest).not.toBeNull();
      const data = manifest as {
        version?: unknown;
        requestId?: unknown;
        pack?: unknown;
        files?: unknown;
      };
      expect(data.version).toBe(RESOURCE_BUNDLE_VERSION);
      expect(data.requestId).toBe("request-1");
      expect(data.pack).toBe("backend");
      expect(Array.isArray(data.files)).toBe(true);
    } finally {
      await reader.close();
    }
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("bundle byte access returns a copy", async () => {
  const root = await fixture();
  try {
    const resolved = await new PackResourceResolver(root).resolve(
      new PackResolveRequest(
        "request-2",
        "backend",
        new LocalPackSource("packs/backend"),
      ),
    );
    const bundle = await createResolvedPackBundle(resolved);
    const first = bundle.toUint8Array();
    const second = bundle.toUint8Array();
    expect(first).not.toBe(second);
    if (first.length > 0) first[0] = first[0] === 0 ? 1 : 0;
    expect(first).not.toEqual(bundle.toUint8Array());
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
