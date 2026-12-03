import { readFile } from "node:fs/promises";
import path from "node:path";
import { createTwoFilesPatch } from "diff";
import { DryvApiClient } from "#root/src/api/client.js";
import { generationEvidencePayload } from "#root/src/api/protocol/evidence.js";
import {
  parseChangeAnalysis,
  parseGenerationEvidence,
} from "#root/src/api/protocol/parsers.js";
import type {
  ChangeAnalysis,
  GenerationEvidence,
} from "#root/src/contracts/api.js";
import type { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import { evidencePackNames } from "./checkpoint-evidence.ts";
import { checkpointSettingsFromUsage } from "./checkpoint-generation.ts";
import { safeCheckpointPath } from "./checkpoint-objects.ts";
import {
  checkpointDigest,
  checkpointRoot,
  readCheckpointIndex,
  readCheckpointObject,
} from "./checkpoints.ts";

export interface ApprovedFileComparison {
  readonly path: string;
  readonly comparison: "approved-to-generated" | "approved-to-workspace";
  readonly previousDigest: string;
  readonly currentDigest: string | null;
  readonly patch: string | null;
  readonly binary: boolean;
}
export interface ApprovedScopeComparison {
  readonly scope: string;
  readonly analysis: ChangeAnalysis;
  readonly files: readonly ApprovedFileComparison[];
}
export interface ApprovedChangeExplanation {
  readonly changed: boolean;
  readonly scopes: readonly ApprovedScopeComparison[];
}
export interface ApprovedComparisonOptions {
  readonly root: string;
  readonly api: string;
  readonly apps: readonly string[];
  readonly stores: readonly string[];
  readonly fullDiff: boolean;
}
function decode(bytes: Uint8Array): string | null {
  if (bytes.includes(0)) return null;
  try {
    return new TextDecoder("utf8", { fatal: true }).decode(bytes);
  } catch {
    return null;
  }
}
async function workspaceBytes(
  root: string,
  file: string,
): Promise<Uint8Array | null> {
  try {
    return await readFile(await safeCheckpointPath(root, file));
  } catch (error: unknown) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return null;
    throw error;
  }
}
function bytes(content: GeneratedArtifact["content"]): Uint8Array | null {
  return content === null
    ? null
    : typeof content === "string"
      ? Buffer.from(content)
      : content;
}

export async function explainApprovedChanges(
  options: ApprovedComparisonOptions,
  artifacts: readonly GeneratedArtifact[],
  evidence: GenerationEvidence,
): Promise<ApprovedChangeExplanation> {
  const usage = await readFile(path.join(options.root, "dryv.yaml"), "utf8");
  const directory = await checkpointRoot(
    options.root,
    checkpointSettingsFromUsage(usage),
    false,
  );
  const index = await readCheckpointIndex(directory);
  const scopes = Object.values(index.scopes).filter((scope) =>
    options.apps.length
      ? scope.scope.startsWith("app:") &&
        scope.apps.some((app) => options.apps.includes(app))
      : options.stores.length
        ? scope.scope.startsWith("store:") &&
          scope.stores.some((store) => options.stores.includes(store))
        : scope.scope === "project",
  );
  if (!scopes.length)
    throw new Error(
      "no approved baseline matches this scope; approve it explicitly first",
    );
  const headers = new Headers({ "Content-Type": "application/json" });
  const active = new Set(evidencePackNames(evidence));
  const reports: ApprovedScopeComparison[] = [];
  for (const scope of scopes) {
    const approved = scope.files.filter(
      (file) => file.pack === null || active.has(file.pack),
    );
    const generated = artifacts.filter(
      (artifact) =>
        artifact.ownership === "managed" &&
        (artifact.pack === null || scope.packs.includes(artifact.pack)),
    );
    const wanted = new Map(
      generated.map((artifact) => [artifact.path, artifact]),
    );
    const previous = parseGenerationEvidence(
      JSON.parse(
        new TextDecoder().decode(
          await readCheckpointObject(directory, scope.evidenceDigest),
        ),
      ),
    );
    if (previous === null)
      throw new Error("approved checkpoint has no generation evidence");
    const paths = [
      ...new Set([
        ...approved.map((file) => file.path),
        ...generated.map((file) => file.path),
      ]),
    ].sort();
    const response = await fetch(
      new URL("/v1/checkpoints/compare", options.api),
      {
        method: "POST",
        headers,
        body: JSON.stringify({
          previous: generationEvidencePayload(previous),
          current: generationEvidencePayload(evidence),
          paths,
          sources: Object.keys(scope.sources),
        }),
        signal: AbortSignal.timeout(60000),
      },
    );
    if (!response.ok)
      throw new Error(
        `approved comparison failed (${response.status}): ${await response.text()}`,
      );
    const analysis = parseChangeAnalysis(await response.json());
    if (analysis === null)
      throw new Error("Engine returned no approved comparison");
    const comparisons: ApprovedFileComparison[] = [];
    let inputsUnchanged = true;
    for (const input of scope.inputs) {
      const actual = await workspaceBytes(options.root, input.path);
      if (actual === null || checkpointDigest(actual) !== input.digest) {
        inputsUnchanged = false;
        break;
      }
    }
    for (const file of approved) {
      const before = await readCheckpointObject(directory, file.digest);
      const artifact = wanted.get(file.path);
      const afterGenerated =
        artifact === undefined ? null : bytes(artifact.content);
      const workspace = await workspaceBytes(options.root, file.path);
      const compare = (
        comparison: ApprovedFileComparison["comparison"],
        current: Uint8Array | null,
      ) => {
        const currentDigest =
          current === null ? null : checkpointDigest(current);
        if (currentDigest === file.digest) return;
        const left = decode(before),
          right = current === null ? "" : decode(current);
        const binary = left === null || right === null;
        comparisons.push({
          path: file.path,
          comparison,
          previousDigest: file.digest,
          currentDigest,
          binary,
          patch:
            options.fullDiff && !binary
              ? createTwoFilesPatch(
                  `approved/${file.path}`,
                  `${comparison}/${file.path}`,
                  left!,
                  right!,
                )
              : null,
        });
      };
      // Stable generated bytes and unchanged declared inputs can reuse the approved final bytes.
      if (
        file.pack !== null &&
        !(
          inputsUnchanged &&
          afterGenerated !== null &&
          checkpointDigest(afterGenerated) === file.generatedDigest
        )
      )
        compare("approved-to-generated", afterGenerated);
      compare("approved-to-workspace", workspace);
      wanted.delete(file.path);
    }
    for (const artifact of wanted.values()) {
      const current = bytes(artifact.content);
      if (current === null) continue;
      const text = decode(current);
      comparisons.push({
        path: artifact.path,
        comparison: "approved-to-generated",
        previousDigest: "missing",
        currentDigest: checkpointDigest(current),
        binary: text === null,
        patch:
          options.fullDiff && text !== null
            ? createTwoFilesPatch(
                `approved/${artifact.path}`,
                `generated/${artifact.path}`,
                "",
                text,
              )
            : null,
      });
    }
    reports.push({ scope: scope.scope, analysis, files: comparisons });
  }
  return {
    changed: reports.some(
      (report) =>
        report.files.length > 0 ||
        report.analysis.causes.length > 0 ||
        report.analysis.effects.length > 0,
    ),
    scopes: reports,
  };
}
