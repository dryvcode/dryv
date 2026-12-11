import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import { readLastAppliedReceipt } from "#root/src/workspace/state.js";

/**
 * Delete artifacts for files Dryv generated earlier that this run no longer produces.
 *
 * A removed or renamed contract would otherwise leave its generated files behind. Only managed files
 * written by a pack activation that produced output in this run are considered, so a run for one
 * application never removes another application's files, and scaffolds the project owns are never
 * recorded as managed. The delete artifacts go through the normal baseline check: a file that was
 * edited by hand after Dryv wrote it is reported as a conflict, not deleted.
 */
export async function staleDeleteArtifacts(
  root: string,
  artifacts: readonly GeneratedArtifact[],
): Promise<readonly GeneratedArtifact[]> {
  let receipt: Awaited<ReturnType<typeof readLastAppliedReceipt>>;
  try {
    receipt = await readLastAppliedReceipt(root);
  } catch {
    return [];
  }
  const packs = new Set(
    artifacts.flatMap((artifact) =>
      artifact.pack === null ? [] : [artifact.pack],
    ),
  );
  const produced = new Set(artifacts.map((artifact) => artifact.path));
  return receipt.artifacts
    .filter(
      (recorded) =>
        recorded.action === "write" &&
        recorded.ownership === "managed" &&
        recorded.pack !== null &&
        packs.has(recorded.pack) &&
        !produced.has(recorded.path),
    )
    .map(
      (recorded) =>
        new GeneratedArtifact(
          `stale:${recorded.id}`,
          recorded.path,
          "delete",
          null,
          [],
          "delete",
          "managed",
          recorded.pack,
          recorded.artifact,
          recorded.role,
        ),
    );
}
