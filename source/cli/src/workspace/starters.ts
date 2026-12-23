import { createHash, randomUUID } from "node:crypto";
import {
  mkdir,
  readdir,
  readFile,
  rename,
  rm,
  writeFile,
} from "node:fs/promises";
import path from "node:path";
import type { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import { projectStatePath } from "./storage.ts";

export function proposalPath(root: string, file: string): string {
  return projectStatePath(
    root,
    "proposals",
    createHash("sha256").update(file).digest("hex") + ".json",
  );
}

async function registered(root: string, file: string): Promise<boolean> {
  try {
    await readFile(proposalPath(root, file));
    return true;
  } catch (error: unknown) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return false;
    throw error;
  }
}

/** Proposals live outside the source tree and are never replayed by saved plans. */
export async function selectStarters(
  root: string,
  artifacts: readonly GeneratedArtifact[],
  managed: ReadonlyMap<string, string>,
  requested?: string,
): Promise<readonly GeneratedArtifact[]> {
  const seen = new Set<string>();
  const selected: GeneratedArtifact[] = [];
  let matched = false;
  for (const artifact of artifacts) {
    const file = artifact.path;
    if (seen.has(file)) throw new Error("Multiple registrations for " + file);
    seen.add(file);
    if (artifact.ownership === "managed") {
      if (await registered(root, file))
        throw new Error(
          "Refusing project-to-managed ownership change for " + file,
        );
      selected.push(artifact);
      continue;
    }
    if (artifact.action !== "write" || artifact.kind !== "text")
      throw new Error("A starter must be a text proposal: " + file);
    if (managed.has(file))
      throw new Error(
        "Refusing managed-to-project ownership change for " + file,
      );
    if (requested === file) {
      selected.push(artifact);
      matched = true;
    }
  }
  if (requested !== undefined && !matched)
    throw new Error("No selected scaffold at " + requested);
  return selected;
}

export async function saveProposals(
  root: string,
  artifacts: readonly GeneratedArtifact[],
): Promise<void> {
  for (const artifact of artifacts) {
    if (artifact.ownership !== "scaffold") continue;
    const target = proposalPath(root, artifact.path);
    const prior = (await registered(root, artifact.path))
      ? decodeProposal(JSON.parse(await readFile(target, "utf8")))
      : null;
    const content = JSON.stringify(
      {
        path: artifact.path,
        pack: artifact.pack,
        artifact: artifact.artifact,
        proposal: artifact.content,
        trace: artifact.trace,
        difference: prior ? compareProposal(prior, artifact) : null,
        digest: createHash("sha256")
          .update(artifact.content ?? "")
          .digest("hex"),
      },
      null,
      2,
    );
    await mkdir(path.dirname(target), { recursive: true });
    const temporary = target + "." + randomUUID();
    try {
      await writeFile(temporary, content, { flag: "wx", mode: 0o600 });
      await rename(temporary, target);
    } finally {
      await rm(temporary, { force: true });
    }
  }
}

interface Proposal {
  path: string;
  pack: string | null;
  artifact: string | null;
  proposal: string;
  trace: readonly Link[];
}

interface Link {
  kind: string;
  id: string;
  reason: string | null;
}

function isLink(item: unknown): item is Link {
  return (
    typeof item === "object" &&
    item !== null &&
    "kind" in item &&
    typeof item.kind === "string" &&
    "id" in item &&
    typeof item.id === "string" &&
    "reason" in item &&
    (item.reason === null || typeof item.reason === "string")
  );
}

function compareProposal(prior: Proposal, next: GeneratedArtifact) {
  function entries(trace: readonly Link[]) {
    return new Map(
      trace
        .filter(
          (t) => t.kind === "responsibility" || t.kind === "contract-fact",
        )
        .map((t) => [t.id, t.reason]),
    );
  }
  const before = entries(prior.trace);
  const after = entries(next.trace);
  const contracts = [...new Set([...before.keys(), ...after.keys()])]
    .sort()
    .filter((id) => before.get(id) !== after.get(id))
    .map((id) => ({
      id,
      before: before.get(id) ?? null,
      after: after.get(id) ?? null,
    }));
  return {
    proposal:
      prior.proposal === next.content
        ? null
        : { before: prior.proposal, after: next.content },
    contracts,
  };
}

function decodeProposal(value: unknown): Proposal {
  if (
    typeof value !== "object" ||
    value === null ||
    !("trace" in value) ||
    !Array.isArray(value.trace) ||
    !value.trace.every(isLink) ||
    !("path" in value) ||
    typeof value.path !== "string" ||
    !("proposal" in value) ||
    typeof value.proposal !== "string" ||
    !("pack" in value) ||
    !(value.pack === null || typeof value.pack === "string") ||
    !("artifact" in value) ||
    !(value.artifact === null || typeof value.artifact === "string")
  )
    throw new Error("Invalid scaffold registration");
  return {
    trace: value.trace,
    path: value.path,
    pack: value.pack,
    artifact: value.artifact,
    proposal: value.proposal,
  };
}

/** Missing in a partial generation has no retirement meaning. Keep retired paths protected. */
export async function inspectStarters(
  root: string,
  artifacts: readonly GeneratedArtifact[],
  partial: boolean,
  finalDirectories: readonly string[],
): Promise<string[]> {
  const directory = projectStatePath(root, "proposals");
  const current = new Map(
    artifacts.filter((a) => a.ownership === "scaffold").map((a) => [a.path, a]),
  );
  const protectedFiles = new Set(current.keys());
  const notes: string[] = [];
  const registrations = await readdir(directory).catch((error: unknown) => {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return [];
    throw error;
  });
  for (const name of registrations.filter((n) => n.endsWith(".json")).sort()) {
    const target = path.join(directory, name);
    const prior = decodeProposal(JSON.parse(await readFile(target, "utf8")));
    if (proposalPath(root, prior.path) !== target)
      throw new Error("Invalid scaffold registration path");
    protectedFiles.add(prior.path);
    const next = current.get(prior.path);
    if (!next) {
      if (!partial) {
        notes.push("Orphaned starter preserved at " + prior.path);
        const ids = new Set(
          prior.trace
            .filter((t) => t.kind === "responsibility")
            .map((t) => t.id),
        );
        for (const candidate of current.values()) {
          if (
            candidate.trace.some(
              (t) => t.kind === "responsibility" && ids.has(t.id),
            )
          ) {
            notes.push(
              "Review binding from " +
                prior.path +
                " to " +
                candidate.path +
                " before verification",
            );
          }
        }
      }
      continue;
    }
    if (prior.pack !== next.pack || prior.artifact !== next.artifact)
      throw new Error("Conflicting starter registration for " + prior.path);
    const difference = compareProposal(prior, next);
    if (difference.contracts.length)
      notes.push(
        "Changed obligations for " +
          prior.path +
          ": " +
          difference.contracts.map((change) => change.id).join(", "),
      );
    if (prior.proposal !== next.content)
      notes.push("Changed proposal for " + prior.path);
  }
  for (const file of protectedFiles) {
    for (const dir of finalDirectories) {
      const relative = path.relative(
        path.resolve(root, dir),
        path.resolve(root, file),
      );
      if (relative !== ".." && !relative.startsWith(".." + path.sep))
        throw new Error(
          "Final action overlaps project-owned " +
            file +
            ". Use a staged files action or a separate destination.",
        );
    }
  }
  return notes;
}
