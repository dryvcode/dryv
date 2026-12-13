import type { AuthoringBuildReference } from "#root/src/api/client.js";
import type { SourceAuthoringBuild } from "#root/src/authoring/build.js";
import { downloadRuntimeIr } from "#root/src/authoring/ir-output.js";
import type { GenerationEvidence } from "#root/src/contracts/api.js";
import { evidencePackNames } from "#root/src/workspace/checkpoint-evidence.js";
import {
  irSourcePaths,
  primaryAuthoringSource,
  sourceNamesForPacks,
} from "#root/src/workspace/checkpoint-generation.js";
import type { WorkspaceSnapshot } from "#root/src/workspace/loader.js";

export type CheckpointIR = Record<
  string,
  { content: string; format: "json" | "yaml" | "jsonl" }
>;

function usageText(snapshot: WorkspaceSnapshot): string {
  const content = snapshot.files.find(
    (file) => file.path === "dryv.yaml",
  )?.content;
  if (content === undefined)
    throw new Error("Dryv project entrypoint missing: dryv.yaml");
  return content;
}

/** Canonical IR of the authored builds. Read it while their sessions are still open. */
export async function compiledCheckpointIR(
  api: string,
  snapshot: WorkspaceSnapshot,
  build: AuthoringBuildReference | null,
  sourceBuilds: readonly SourceAuthoringBuild[],
): Promise<CheckpointIR> {
  const usage = usageText(snapshot);
  const compiled = [
    ...(build === null
      ? []
      : [{ source: build.source ?? primaryAuthoringSource(usage), build }]),
    ...sourceBuilds,
  ];
  const result: CheckpointIR = {};
  for (const entry of compiled)
    result[entry.source] = {
      content: new TextDecoder().decode(
        await downloadRuntimeIr(
          api,
          entry.build.sessionId,
          entry.build.buildId,
          "json",
        ),
      ),
      format: "json",
    };
  return result;
}

/** Adds declared IR files and keeps only the sources the generated packs used. */
export function usedCheckpointIR(
  snapshot: WorkspaceSnapshot,
  compiled: CheckpointIR,
  evidence: GenerationEvidence,
): CheckpointIR {
  const usage = usageText(snapshot);
  const used = sourceNamesForPacks(usage, evidencePackNames(evidence));
  const result: CheckpointIR = { ...compiled };
  for (const source of irSourcePaths(usage).filter((item) =>
    used.has(item.name),
  )) {
    const file = snapshot.files.find((item) => item.path === source.path);
    if (file)
      result[source.name] = {
        content: file.content,
        format: source.path.endsWith(".jsonl")
          ? "jsonl"
          : source.path.endsWith(".json")
            ? "json"
            : "yaml",
      };
  }
  for (const source of Object.keys(result))
    if (!used.has(source)) delete result[source];
  return result;
}
