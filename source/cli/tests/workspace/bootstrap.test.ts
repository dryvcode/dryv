import { expect, test } from "bun:test";
import { mkdir, mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { loadBootstrapWorkspace } from "#root/src/workspace/bootstrap.js";
import { loadDryvWorkspace } from "#root/src/workspace/loader.js";

test("bootstrap workspace contains only dryv.yaml and optional lock", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-bootstrap-"));
  try {
    await writeFile(path.join(root, "dryv.yaml"), "version: dryv/v1alpha1\n");
    await mkdir(path.join(root, "dryv"));
    await writeFile(
      path.join(root, "dryv", "dryv.lock.yaml"),
      "version: dryv.lock/v1alpha1\n",
    );
    await writeFile(
      path.join(root, "unrelated.ts"),
      "export const ignored = true;\n",
    );

    const workspace = await loadBootstrapWorkspace(root);
    expect(workspace.files.map((file) => file.path)).toEqual([
      "dryv.yaml",
      "dryv/dryv.lock.yaml",
    ]);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("bootstrap rejects symlink entrypoint", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-bootstrap-link-"));
  try {
    await writeFile(path.join(root, "real.yaml"), "version: dryv/v1alpha1\n");
    await symlink("real.yaml", path.join(root, "dryv.yaml"));
    await expect(loadBootstrapWorkspace(root)).rejects.toThrow(
      /must not be a symlink/,
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("Dryv workspace rejects a root without dryv.yaml before upload", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-no-project-"));
  try {
    await writeFile(
      path.join(root, "unrelated.ts"),
      "export const value = true;\n",
    );
    await expect(loadDryvWorkspace(root)).rejects.toThrow(
      /Dryv bootstrap file not found: dryv\.yaml/,
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("Dryv workspace rejects an entrypoint excluded from upload", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-ignored-project-"));
  try {
    await writeFile(path.join(root, "dryv.yaml"), "version: dryv/v1alpha1\n");
    await writeFile(
      path.join(root, "dryv.yaml"),
      "version: dryv/v1alpha1\nignore: [dryv.yaml]\n",
    );
    await expect(loadDryvWorkspace(root)).rejects.toThrow(
      /Dryv project entrypoint was excluded from workspace upload: dryv\.yaml/,
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
