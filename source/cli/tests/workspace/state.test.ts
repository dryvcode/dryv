import { expect, test } from "bun:test";
import {
  chmod,
  mkdir,
  mkdtemp,
  readFile,
  rm,
  writeFile,
} from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import {
  GeneratedArtifact,
  TraceReference,
} from "#root/src/contracts/foundation.js";
import {
  ArtifactChange,
  applyArtifactChanges,
} from "#root/src/workspace/artifacts.js";
import {
  buildApplyJournal,
  buildEvidenceSnapshot,
  buildLastAppliedReceipt,
  buildSavedPlanBundle,
  contentDigest,
  parseLastAppliedReceipt,
  prepareRunLog,
  readApplyJournal,
  readJournalBlob,
  readLastAppliedReceipt,
  readSavedPlanBlob,
  readSavedPlanBundle,
  writeApplyJournal,
  writeLastAppliedReceipt,
  writeSavedPlanBundle,
} from "#root/src/workspace/state.js";
import { cleanStorage, projectStatePath } from "#root/src/workspace/storage.js";

const APPLIED_AT = "2026-10-05T00:00:00.000Z";
const evidence = buildEvidenceSnapshot("run-1", [], 0);

function managedChange(): ArtifactChange {
  return new ArtifactChange(
    "modify",
    new GeneratedArtifact(
      "artifact:user",
      "src/user.ts",
      "write",
      "new user\n",
      [new TraceReference("render", "artifact:user", "rendered")],
      "text",
      "managed",
      "backend",
      "entity",
      "model",
    ),
    "old user\n",
  );
}

test("last-applied receipt records managed artifact identities and digests", () => {
  const deleted = new ArtifactChange(
    "delete",
    new GeneratedArtifact("artifact:old", "src/old.ts", "delete", null, []),
    "old file\n",
  );
  const scaffold = new ArtifactChange(
    "skip",
    new GeneratedArtifact(
      "artifact:scaffold",
      "src/custom.ts",
      "write",
      "generated\n",
      [],
      "text",
      "scaffold",
    ),
    "custom\n",
  );

  const receipt = buildLastAppliedReceipt(
    "run-1",
    [scaffold, deleted, managedChange()],
    evidence,
    APPLIED_AT,
  );

  expect(receipt).toEqual({
    version: "dryv.generation-state/v1alpha1",
    runId: "run-1",
    appliedAt: APPLIED_AT,
    evidence,
    artifacts: [
      {
        id: "artifact:old",
        path: "src/old.ts",
        action: "delete",
        ownership: "managed",
        pack: null,
        artifact: null,
        role: null,
        expectedCurrentDigest: contentDigest("old file\n"),
        appliedDigest: "missing",
      },
      {
        id: "artifact:user",
        path: "src/user.ts",
        action: "write",
        ownership: "managed",
        pack: "backend",
        artifact: "entity",
        role: "model",
        expectedCurrentDigest: contentDigest("old user\n"),
        appliedDigest: contentDigest("new user\n"),
      },
    ],
  });
});

test("last-applied receipt is written atomically and read through strict validation", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-state-"));
  try {
    const oldReceipt = buildLastAppliedReceipt("run-0", [], null, APPLIED_AT);
    await writeLastAppliedReceipt(root, oldReceipt);
    const receipt = buildLastAppliedReceipt(
      "run-1",
      [managedChange()],
      evidence,
      APPLIED_AT,
    );

    await writeLastAppliedReceipt(root, receipt);

    expect(await readLastAppliedReceipt(root)).toEqual(receipt);
    expect(
      JSON.parse(
        await readFile(
          projectStatePath(root, "state", "runs", "run-1.json"),
          "utf8",
        ),
      ),
    ).toEqual(receipt);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("last-applied receipt parser rejects malformed or untrusted state", () => {
  const valid = buildLastAppliedReceipt(
    "run-1",
    [managedChange()],
    evidence,
    APPLIED_AT,
  );
  expect(() => JSON.parse("{")).toThrow();
  expect(() =>
    parseLastAppliedReceipt({ ...valid, version: "dryv.generation-state/v9" }),
  ).toThrow("unsupported generation state version");
  expect(() =>
    parseLastAppliedReceipt({
      ...valid,
      artifacts: [{ ...valid.artifacts[0], appliedDigest: "sha256:nope" }],
    }),
  ).toThrow("appliedDigest");
  expect(() =>
    parseLastAppliedReceipt({
      ...valid,
      artifacts: [{ ...valid.artifacts[0], path: "../escape.ts" }],
    }),
  ).toThrow("portable relative path");
  expect(() =>
    parseLastAppliedReceipt({
      version: valid.version,
      runId: valid.runId,
      appliedAt: APPLIED_AT,
      artifacts: [],
    }),
  ).toThrow("evidence");
  expect(() => parseLastAppliedReceipt({ ...valid, extra: true })).toThrow(
    "unsupported field extra",
  );
});

test("saved plan bundle stores exact desired blobs by digest and verifies them on read", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-plan-"));
  try {
    const change = managedChange();
    const bundle = buildSavedPlanBundle(
      "run-1",
      [change],
      evidence,
      APPLIED_AT,
    );

    await writeSavedPlanBundle(root, bundle, [change]);

    expect(await readSavedPlanBundle(root, "run-1")).toEqual(bundle);
    const blob = await readSavedPlanBlob(
      root,
      "run-1",
      contentDigest("new user\n"),
    );
    expect(Buffer.from(blob).toString("utf8")).toBe("new user\n");

    const blobPath = projectStatePath(
      root,
      "plans",
      "run-1",
      "artifacts",
      contentDigest("new user\n").replace("sha256:", "sha256-"),
    );
    await writeFile(blobPath, "corrupt\n");
    await expect(
      readSavedPlanBlob(root, "run-1", contentDigest("new user\n")),
    ).rejects.toThrow("blob digest mismatch");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("apply journal persists managed before-state needed for future undo", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-journal-"));
  try {
    const change = managedChange();
    const journal = buildApplyJournal("run-1", [change], APPLIED_AT);

    await writeApplyJournal(root, journal, [change]);

    expect(await readApplyJournal(root, "run-1")).toEqual(journal);
    expect(journal.entries[0]?.previousKind).toBe("text");
    const blob = await readJournalBlob(
      root,
      "run-1",
      contentDigest("old user\n"),
    );
    expect(Buffer.from(blob).toString("utf8")).toBe("old user\n");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("apply journal preserves binary and missing previous-state kind for undo", async () => {
  const binary = new Uint8Array([0, 1, 2, 255]);
  const binaryChange = new ArtifactChange(
    "modify",
    new GeneratedArtifact(
      "artifact:binary",
      "asset.bin",
      "write",
      new Uint8Array([3, 4]),
      [],
      "binary",
    ),
    binary,
  );
  const createChange = new ArtifactChange(
    "create",
    new GeneratedArtifact("artifact:new", "new.txt", "write", "new\n", []),
    null,
  );

  const journal = buildApplyJournal(
    "run-1",
    [binaryChange, createChange],
    APPLIED_AT,
  );

  expect(
    journal.entries.find((entry) => entry.path === "asset.bin")?.previousKind,
  ).toBe("binary");
  expect(
    journal.entries.find((entry) => entry.path === "asset.bin")?.previousDigest,
  ).toBe(contentDigest(binary));
  expect(
    journal.entries.find((entry) => entry.path === "new.txt")?.previousKind,
  ).toBe("missing");
  expect(
    journal.entries.find((entry) => entry.path === "new.txt")
      ?.previousBlobDigest,
  ).toBeNull();
});

test("failed file transaction does not advance last-applied receipt", async () => {
  const root = await mkdtemp(
    path.join(os.tmpdir(), "dryv-failed-apply-state-"),
  );
  const lockedDirectory = path.join(root, "locked");
  try {
    await writeFile(path.join(root, "first.ts"), "old first\n");
    await mkdir(lockedDirectory);
    await chmod(lockedDirectory, 0o500);
    const oldReceipt = buildLastAppliedReceipt("run-0", [], null, APPLIED_AT);
    await writeLastAppliedReceipt(root, oldReceipt);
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

    await writeApplyJournal(
      root,
      buildApplyJournal("run-1", changes, APPLIED_AT),
      changes,
    );
    await expect(applyArtifactChanges(root, changes)).rejects.toThrow();

    expect(await readLastAppliedReceipt(root)).toEqual(oldReceipt);
  } finally {
    await chmod(lockedDirectory, 0o700).catch(() => undefined);
    await rm(root, { recursive: true, force: true });
  }
});

test("state retention keeps newest entries and preserves the active entry", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-retention-"));
  try {
    for (let index = 0; index < 25; index += 1) {
      await writeLastAppliedReceipt(
        root,
        buildLastAppliedReceipt(
          `run-${String(index).padStart(2, "0")}`,
          [],
          null,
          APPLIED_AT,
        ),
      );
    }

    await expect(
      readFile(projectStatePath(root, "state", "runs", "run-00.json"), "utf8"),
    ).rejects.toThrow();
    expect(await readLastAppliedReceipt(root)).toEqual(
      buildLastAppliedReceipt("run-24", [], null, APPLIED_AT),
    );
    expect(
      await readFile(
        projectStatePath(root, "state", "runs", "run-24.json"),
        "utf8",
      ),
    ).toContain("run-24");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("run logs are created in the local logs state boundary", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-logs-"));
  try {
    const logPath = await prepareRunLog(root, "run-1");

    expect(logPath).toBe(projectStatePath(root, "logs", "run-1.log"));
    expect(await readFile(logPath, "utf8")).toBe("");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("journal and plan state skip scaffold changes", async () => {
  const scaffold = new ArtifactChange(
    "create",
    new GeneratedArtifact(
      "artifact:scaffold",
      "src/custom.ts",
      "write",
      "generated\n",
      [],
      "text",
      "scaffold",
    ),
  );

  expect(
    buildSavedPlanBundle("run-1", [scaffold], evidence, APPLIED_AT).artifacts,
  ).toEqual([]);
  expect(buildApplyJournal("run-1", [scaffold], APPLIED_AT).entries).toEqual(
    [],
  );
});

test("cleanStorage removes legacy in-project storage and honours dry runs", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-clean-"));
  try {
    await mkdir(path.join(root, ".dryv", "plans", "old"), { recursive: true });
    await mkdir(path.join(root, ".dryv", "ir"), { recursive: true });
    await writeFile(
      path.join(root, ".dryv", "plans", "old", "plan.json"),
      "{}",
    );

    const preview = await cleanStorage({ root, dryRun: true });
    expect(preview.entries.map((entry) => entry.reason)).toContain(
      "legacy in-project storage",
    );
    await readFile(path.join(root, ".dryv", "plans", "old", "plan.json"));

    await cleanStorage({ root });
    await expect(
      readFile(path.join(root, ".dryv", "plans", "old", "plan.json")),
    ).rejects.toThrow();
    // Generated IR output is user-facing and must not be touched.
    await mkdir(path.join(root, ".dryv", "ir"), { recursive: true });
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
