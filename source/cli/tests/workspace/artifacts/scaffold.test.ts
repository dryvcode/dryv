import { expect, test } from "bun:test";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import {
  applyArtifactChanges,
  inspectArtifactChanges,
} from "#root/src/workspace/artifacts.js";

test("scaffolds are created when missing and never touched once they exist", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-scaffold-"));
  try {
    const scaffold = new GeneratedArtifact(
      "artifact:login-usecase",
      "login.usecase.ts",
      "write",
      "// generated\n",
      [],
      "text",
      "scaffold",
    );
    const managed = new GeneratedArtifact(
      "artifact:login-dto",
      "login.dto.ts",
      "write",
      "// dto\n",
      [],
      "text",
    );

    const first = await inspectArtifactChanges(root, [scaffold, managed]);
    expect(first.map((change) => change.kind)).toEqual(["create", "create"]);
    await applyArtifactChanges(root, first);

    await writeFile(path.join(root, "login.usecase.ts"), "// hand-written\n");
    await writeFile(path.join(root, "login.dto.ts"), "// edited\n");
    const second = await inspectArtifactChanges(root, [scaffold, managed]);
    expect(second.map((change) => change.kind)).toEqual(["skip", "modify"]);
    await applyArtifactChanges(root, second);

    expect(await readFile(path.join(root, "login.usecase.ts"), "utf8")).toBe(
      "// hand-written\n",
    );
    expect(await readFile(path.join(root, "login.dto.ts"), "utf8")).toBe(
      "// dto\n",
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("only an explicit starter wins creation, deletion never opts back in", async () => {
  const { selectStarters, inspectStarters, saveProposals, proposalPath } =
    await import("#root/src/workspace/starters.js");
  const root = await mkdtemp(path.join(os.tmpdir(), "starter-"));
  const previous = process.env.DRYV_STATE_HOME;
  process.env.DRYV_STATE_HOME = path.join(root, "local");
  try {
    const file = "provider.rs";
    const proposal = new GeneratedArtifact(
      "a",
      file,
      "write",
      "unimplemented",
      [],
      "text",
      "scaffold",
    );
    const registered = new GeneratedArtifact(
      "a",
      file,
      "write",
      "replacement",
      [],
      "text",
    );
    const choose = (requested?: string) =>
      selectStarters(root, [proposal], new Map(), requested);
    expect(await choose()).toEqual([]);
    await expect(choose("different")).rejects.toThrow("No selected");
    await expect(
      selectStarters(root, [proposal], new Map([[file, "old"]])),
    ).rejects.toThrow("managed-to-project");
    await saveProposals(root, [proposal]);
    expect(await inspectStarters(root, [], true, [])).toEqual([]);
    expect(await inspectStarters(root, [], false, [])).toEqual([
      "Orphaned starter preserved at provider.rs",
    ]);
    await expect(inspectStarters(root, [], true, ["."])).rejects.toThrow(
      "Final action overlaps",
    );
    await expect(
      inspectStarters(
        root,
        [
          new GeneratedArtifact(
            "b",
            file,
            "write",
            "other",
            [],
            "text",
            "scaffold",
            "different",
          ),
        ],
        false,
        [],
      ),
    ).rejects.toThrow("Conflicting");
    await expect(selectStarters(root, [registered], new Map())).rejects.toThrow(
      "project-to-managed",
    );
    const changes = await inspectArtifactChanges(root, await choose(file));
    const attempts = await Promise.allSettled([
      applyArtifactChanges(root, changes),
      applyArtifactChanges(root, changes),
    ]);
    expect(attempts.filter((item) => item.status === "fulfilled")).toHaveLength(
      1,
    );
    const target = path.join(root, file);
    await writeFile(target, "// authored\n");
    await saveProposals(root, [
      new GeneratedArtifact(
        "a",
        file,
        "write",
        "updated",
        [],
        "text",
        "scaffold",
      ),
    ]);
    expect(await readFile(proposalPath(root, file), "utf8")).toContain(
      "updated",
    );
    await applyArtifactChanges(
      root,
      await inspectArtifactChanges(root, await choose(file)),
    );
    expect(await readFile(target, "utf8")).toBe("// authored\n");
    await rm(target);
    expect(await choose()).toEqual([]);
  } finally {
    if (previous === undefined) delete process.env.DRYV_STATE_HOME;
    else process.env.DRYV_STATE_HOME = previous;
    await rm(root, { recursive: true, force: true });
  }
});

test("proposal review follows the responsibility across moves and detects semantic changes", async () => {
  const { inspectStarters, saveProposals, proposalPath } = await import(
    "#root/src/workspace/starters.js"
  );
  const { TraceReference } = await import("#root/src/contracts/foundation.js");
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-diff-"));
  const proposal = (
    file: string,
    pack: string,
    digest: string,
    signature: string,
  ) =>
    new GeneratedArtifact(
      "check",
      file,
      "write",
      signature,
      [
        new TraceReference("responsibility", "read:service", digest),
        new TraceReference("contract-fact", "read:service/query", digest),
      ],
      "text",
      "scaffold",
      pack,
    );
  try {
    const original = proposal("original.rs", "one", "a", "read()");
    const changed = proposal("original.rs", "one", "b", "read()");
    const moved = proposal("new.rs", "two", "b", "read(input)");
    await saveProposals(root, [original]);
    expect(
      (await inspectStarters(root, [changed], false, [])).join(" "),
    ).toContain("read:service/query");
    await saveProposals(root, [changed]);
    const review = await readFile(proposalPath(root, original.path), "utf8");
    expect(JSON.parse(review).difference).toEqual({
      proposal: null,
      contracts: [
        { id: "read:service", before: "a", after: "b" },
        { id: "read:service/query", before: "a", after: "b" },
      ],
    });
    expect(await inspectStarters(root, [moved], true, [])).toEqual([]);
    expect(
      (await inspectStarters(root, [moved], false, [])).join(" "),
    ).toContain("original.rs to new.rs");
    await saveProposals(root, [moved]);
    expect(await readFile(proposalPath(root, original.path), "utf8")).toBe(
      review,
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
