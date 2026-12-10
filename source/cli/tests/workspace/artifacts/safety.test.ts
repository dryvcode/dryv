import { expect, test } from "bun:test";
import {
  access,
  chmod,
  mkdir,
  mkdtemp,
  readFile,
  rm,
  symlink,
  writeFile,
} from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { reportedConflicts } from "#root/src/cli/reporting/generation.js";
import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import {
  ArtifactChange,
  applyArtifactChanges,
  inspectArtifactChanges,
  ManagedArtifactConflictError,
  resolveSafeProjectPath,
} from "#root/src/workspace/artifacts.js";
import { buildDriftFacts } from "#root/src/workspace/drift.js";
import {
  buildLastAppliedReceipt,
  contentDigest,
} from "#root/src/workspace/state.js";

test("artifact paths are resolved safely when the client root is relative", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-relative-root-"));
  try {
    const relativeRoot = path.relative(process.cwd(), root);
    expect(resolveSafeProjectPath(relativeRoot, "generated/User.ts")).toBe(
      path.join(root, "generated", "User.ts"),
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("artifact path traversal is rejected before filesystem access", () => {
  expect(() => resolveSafeProjectPath(".", "../outside.txt")).toThrow(
    "escapes project root",
  );
  expect(() => resolveSafeProjectPath(".", "/outside.txt")).toThrow(
    "escapes project root",
  );
  expect(() => resolveSafeProjectPath(".", "generated\\outside.txt")).toThrow(
    "portable relative path",
  );
});

test("client refuses to inspect generated output through a directory symlink", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-symlink-root-"));
  const outside = await mkdtemp(
    path.join(os.tmpdir(), "dryv-symlink-outside-"),
  );
  try {
    await mkdir(path.join(root, "generated"), { recursive: true });
    await symlink(outside, path.join(root, "generated", "escape"), "dir");
    const artifact = new GeneratedArtifact(
      "artifact:user",
      "generated/escape/User.ts",
      "write",
      "export interface User {}\n",
      [],
      "text",
    );

    await expect(inspectArtifactChanges(root, [artifact])).rejects.toThrow(
      "refusing to write through symbolic link",
    );
  } finally {
    await rm(root, { recursive: true, force: true });
    await rm(outside, { recursive: true, force: true });
  }
});

test("apply verifies all current content preconditions before mutating files", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-precondition-root-"));
  try {
    await writeFile(path.join(root, "first.ts"), "old first\n");
    await writeFile(path.join(root, "second.ts"), "newer second\n");

    const changes = [
      new ArtifactChange(
        "modify",
        new GeneratedArtifact(
          "artifact:first",
          "first.ts",
          "write",
          "new first\n",
          [],
        ),
        "old first\n",
      ),
      new ArtifactChange(
        "modify",
        new GeneratedArtifact(
          "artifact:second",
          "second.ts",
          "write",
          "new second\n",
          [],
        ),
        "old second\n",
      ),
    ];

    await expect(applyArtifactChanges(root, changes)).rejects.toThrow(
      "generated output precondition failed for second.ts",
    );
    expect(await readFile(path.join(root, "first.ts"), "utf8")).toBe(
      "old first\n",
    );
    expect(await readFile(path.join(root, "second.ts"), "utf8")).toBe(
      "newer second\n",
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("apply rolls back completed writes when a later write fails", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-rollback-root-"));
  const lockedDirectory = path.join(root, "locked");
  try {
    await writeFile(path.join(root, "first.ts"), "old first\n");
    await mkdir(lockedDirectory);
    await chmod(lockedDirectory, 0o500);

    const changes = [
      new ArtifactChange(
        "modify",
        new GeneratedArtifact(
          "artifact:first",
          "first.ts",
          "write",
          "new first\n",
          [],
        ),
        "old first\n",
      ),
      new ArtifactChange(
        "create",
        new GeneratedArtifact(
          "artifact:second",
          "locked/second.ts",
          "write",
          "new second\n",
          [],
        ),
      ),
    ];

    await expect(applyArtifactChanges(root, changes)).rejects.toThrow();
    expect(await readFile(path.join(root, "first.ts"), "utf8")).toBe(
      "old first\n",
    );
    await expect(
      access(path.join(root, "locked", "second.ts")),
    ).rejects.toThrow();
  } finally {
    await chmod(lockedDirectory, 0o700).catch(() => undefined);
    await rm(root, { recursive: true, force: true });
  }
});

test("manual edits plus definition changes block the batch unless resolved", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-managed-conflict-"));
  try {
    await writeFile(path.join(root, "manual.ts"), "developer edit\n");
    await writeFile(path.join(root, "safe.ts"), "old safe\n");
    const artifacts = [
      new GeneratedArtifact(
        "artifact:manual",
        "manual.ts",
        "write",
        "new generated\n",
        [],
      ),
      new GeneratedArtifact(
        "artifact:safe",
        "safe.ts",
        "write",
        "new safe\n",
        [],
      ),
    ];
    const baselineDigests = new Map([
      ["manual.ts", contentDigest("old generated\n")],
      ["safe.ts", contentDigest("old safe\n")],
    ]);
    const changes = await inspectArtifactChanges(root, artifacts);

    await expect(
      applyArtifactChanges(root, changes, {
        baselineDigests,
        conflictResolution: "block",
      }),
    ).rejects.toBeInstanceOf(ManagedArtifactConflictError);
    expect(await readFile(path.join(root, "manual.ts"), "utf8")).toBe(
      "developer edit\n",
    );
    expect(await readFile(path.join(root, "safe.ts"), "utf8")).toBe(
      "old safe\n",
    );

    const kept = await applyArtifactChanges(root, changes, {
      baselineDigests,
      conflictResolution: "keep",
    });
    expect(kept.map((change) => change.artifact.path)).toEqual(["safe.ts"]);
    expect(await readFile(path.join(root, "manual.ts"), "utf8")).toBe(
      "developer edit\n",
    );
    expect(await readFile(path.join(root, "safe.ts"), "utf8")).toBe(
      "new safe\n",
    );

    const overwriteChanges = await inspectArtifactChanges(root, artifacts);
    await applyArtifactChanges(root, overwriteChanges, {
      baselineDigests,
      conflictResolution: "overwrite",
    });
    expect(await readFile(path.join(root, "manual.ts"), "utf8")).toBe(
      "new generated\n",
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("overwrite clears the reported conflict and establishes a new receipt digest", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-overwrite-"));
  try {
    const file = "schema.sql";
    const desired = "CREATE TABLE geography (id bigint);\n";
    await writeFile(path.join(root, file), "-- manual edit\n");
    const artifact = new GeneratedArtifact(
      "schema",
      file,
      "write",
      desired,
      [],
    );
    const baselineDigests = new Map([
      [file, contentDigest("-- old generated\n")],
    ]);
    const conflicts = await buildDriftFacts(root, [artifact], baselineDigests);
    expect(conflicts[0]?.classification).toBe(
      "manual-drift-and-generation-change",
    );
    expect(reportedConflicts(conflicts, undefined)).toEqual(conflicts);
    expect(reportedConflicts(conflicts, "block")).toEqual(conflicts);
    expect(reportedConflicts(conflicts, "keep")).toEqual(conflicts);
    expect(reportedConflicts(conflicts, "overwrite")).toEqual([]);

    const changes = await inspectArtifactChanges(root, [artifact]);
    const applied = await applyArtifactChanges(root, changes, {
      baselineDigests,
      conflictResolution: "overwrite",
    });
    const receipt = buildLastAppliedReceipt("geography-overwrite", applied);
    const newBaseline = new Map(
      receipt.artifacts.map(({ path, appliedDigest }) => [path, appliedDigest]),
    );
    expect(newBaseline.get(file)).toBe(contentDigest(desired));
    const nextRun = await buildDriftFacts(root, [artifact], newBaseline);
    expect(nextRun[0]?.classification).toBe("unchanged");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
