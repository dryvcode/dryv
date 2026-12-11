import { readFile } from "node:fs/promises";

import type { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import { resolveSafeProjectPath } from "./artifacts.ts";
import { contentDigest } from "./state.ts";

export type DriftKind =
  | "unchanged"
  | "manual-drift-only"
  | "generation-change-only"
  | "already-matches-desired"
  | "manual-drift-and-generation-change"
  | "evidence-unavailable";

export interface DriftFact {
  readonly path: string;
  readonly artifact: string;
  readonly ownership: "managed" | "scaffold";
  readonly classification: DriftKind;
  readonly currentDigest: string;
  readonly baselineDigest: string | null;
  readonly desiredDigest: string;
}

export function generatedDigest(artifact: {
  readonly action: "write" | "delete";
  readonly content: string | Uint8Array | null;
}): string {
  return contentDigest(artifact.action === "delete" ? null : artifact.content);
}

export async function currentDigest(
  root: string,
  relativePath: string,
): Promise<string> {
  try {
    return contentDigest(
      await readFile(resolveSafeProjectPath(root, relativePath)),
    );
  } catch {
    return "missing";
  }
}

export function classifyDrift(
  baseline: string | null,
  current: string,
  desired: string,
): DriftKind {
  if (baseline === null) return "evidence-unavailable";
  if (baseline === current && baseline === desired) return "unchanged";
  if (current !== baseline && desired === baseline) return "manual-drift-only";
  if (current === baseline && desired !== baseline)
    return "generation-change-only";
  if (current !== baseline && desired !== baseline && current === desired)
    return "already-matches-desired";
  return "manual-drift-and-generation-change";
}

export async function buildDriftFacts(
  root: string,
  artifacts: readonly GeneratedArtifact[],
  receiptArtifacts: ReadonlyMap<string, string>,
): Promise<readonly DriftFact[]> {
  const facts: DriftFact[] = [];
  for (const artifact of artifacts) {
    const current = await currentDigest(root, artifact.path);
    const desired = generatedDigest(artifact);
    if (artifact.ownership === "scaffold") {
      facts.push({
        path: artifact.path,
        artifact: artifact.id,
        ownership: "scaffold",
        classification: "evidence-unavailable",
        currentDigest: current,
        baselineDigest: null,
        desiredDigest: desired,
      });
      continue;
    }
    const baseline = receiptArtifacts.get(artifact.path) ?? null;
    facts.push({
      path: artifact.path,
      artifact: artifact.id,
      ownership: "managed",
      classification: classifyDrift(baseline, current, desired),
      currentDigest: current,
      baselineDigest: baseline,
      desiredDigest: desired,
    });
  }
  return Object.freeze(
    facts.sort((left, right) => left.path.localeCompare(right.path)),
  );
}
