import { temporaryDirectories } from "#root/tests/support/workspace.ts";
import { afterEach, expect, test } from "bun:test";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

import { VirtualFile } from "#root/src/contracts/foundation.js";
import {
  GitPackSource,
  LocalPackSource,
  PackResolveRequest,
} from "#root/src/resources/contracts.js";
import { materializeUsagePacks } from "#root/src/resources/materialize.js";
import { PackResourceResolver } from "#root/src/resources/resolver.js";
import { WorkspaceSnapshot } from "#root/src/workspace/loader.js";

const temporary = temporaryDirectories();
afterEach(temporary.cleanup);
const createTempRoot = temporary.create;

async function streamText(stream: ReadableStream<Uint8Array>): Promise<string> {
  return await new Response(stream).text();
}

async function git(cwd: string, ...args: string[]): Promise<string> {
  const executable = Bun.which("git", { cwd });
  if (executable === null) throw new Error("Git is required for this test");
  const process = Bun.spawn([executable, ...args], {
    cwd,
    stdout: "pipe",
    stderr: "pipe",
  });
  const [exitCode, stdout, stderr] = await Promise.all([
    process.exited,
    streamText(process.stdout),
    streamText(process.stderr),
  ]);
  if (exitCode !== 0)
    throw new Error(stderr.trim() || `Git exited with ${exitCode}`);
  return stdout.trim();
}

test("resolves a local pack with deterministic content provenance", async () => {
  const root = await createTempRoot();
  const pack = path.join(root, "packs", "local");
  await mkdir(path.join(pack, "templates"), { recursive: true });
  await writeFile(
    path.join(pack, "dryv.pack.yaml"),
    "version: dryv.pack/v1alpha1\n",
    "utf8",
  );
  await writeFile(
    path.join(pack, "templates", "model.hbs"),
    "{{name}}\n",
    "utf8",
  );

  const resolver = new PackResourceResolver(root);
  const result = await resolver.resolve(
    new PackResolveRequest(
      "req-local",
      "local",
      new LocalPackSource("./packs/local"),
    ),
  );

  expect(result.requestId).toBe("req-local");
  expect(result.provenance.provider).toBe("client.local");
  expect(result.files[0]?.path).toBe("dryv.pack.yaml");
  expect(result.contentDigest).toBe(result.provenance.contentDigest);
});

test("local pack materialization needs no credential store", async () => {
  const root = await createTempRoot();
  const config = `version: dryv/v1alpha1
sources:
  packs:
    local:
      path: packs
packs:
  server:
    source:
      $ref: "#/sources/packs/local"
      path: inject/backend/nestjs
`;
  const file = new VirtualFile("dryv.yaml", config);
  const snapshot = new WorkspaceSnapshot(
    root,
    [file],
    "filesystem",
    [],
    Buffer.byteLength(config),
  );
  const result = await materializeUsagePacks(snapshot);

  expect(result.files).toEqual([file]);
  expect(result.packs).toEqual([]);
});

test("rejects a local pack path that escapes the project", async () => {
  const root = await createTempRoot();
  const resolver = new PackResourceResolver(root);

  await expect(
    resolver.resolve(
      new PackResolveRequest(
        "req-bad",
        "bad",
        new LocalPackSource("../outside"),
      ),
    ),
  ).rejects.toThrow(/must not escape/);
});

test("resolves a Git pack through native Git without a Dryv credential store", async () => {
  const root = await createTempRoot();
  const origin = path.join(root, "origin");
  await mkdir(path.join(origin, "pack", "templates"), { recursive: true });
  await git(origin, "init", "--quiet");
  await git(origin, "config", "user.name", "Dryv Test");
  await git(origin, "config", "user.email", "dryv@example.invalid");
  await writeFile(
    path.join(origin, "pack", "dryv.pack.yaml"),
    "version: dryv.pack/v1alpha1\n",
    "utf8",
  );
  await writeFile(
    path.join(origin, "pack", "templates", "value.hbs"),
    "{{value}}\n",
    "utf8",
  );
  await git(origin, "add", ".");
  await git(origin, "commit", "--quiet", "-m", "pack");
  const revision = await git(origin, "rev-parse", "HEAD");

  const project = path.join(root, "project");
  await mkdir(project);
  const resolver = new PackResourceResolver(project, {
    git: { cacheRoot: path.join(root, "cache") },
  });
  const result = await resolver.resolve(
    new PackResolveRequest(
      "req-git",
      "git-pack",
      new GitPackSource(origin, revision, "pack"),
    ),
  );

  expect(result.provenance.provider).toBe("client.git-native");
  if (result.provenance.provider !== "client.git-native") {
    throw new Error("expected Git provenance");
  }
  expect(result.provenance.resolvedRevision).toBe(revision);
  expect(result.provenance.requestedRevision).toBe(revision);
  expect(result.provenance.path).toBe("pack");
  expect(result.files.some((file) => file.path === "templates/value.hbs")).toBe(
    true,
  );

  await expect(
    resolver.resolve(
      new PackResolveRequest(
        "req-root-strict",
        "root",
        new GitPackSource(origin, revision),
      ),
    ),
  ).rejects.toThrow(/does not contain dryv.pack.yaml/);

  const collectionResolver = new PackResourceResolver(project, {
    git: { cacheRoot: path.join(root, "cache"), requirePackManifest: false },
  });
  const collection = await collectionResolver.resolve(
    new PackResolveRequest(
      "req-collection",
      "collection",
      new GitPackSource(origin, revision),
    ),
  );
  expect(
    collection.files.some((file) => file.path === "pack/dryv.pack.yaml"),
  ).toBe(true);
});
