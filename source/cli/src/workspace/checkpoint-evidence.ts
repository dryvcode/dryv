import path from "node:path";
import { generationEvidencePayload } from "#root/src/api/protocol/evidence.js";
import {
  AuthoringSourceLocation,
  AuthoringSourceProvenance,
  GenerationEvidence,
  GenerationTrace,
} from "#root/src/contracts/api.js";

/** Portable trace encoding: source provenance may never archive a workstation path. */
export function encodeCheckpointEvidence(
  root: string,
  evidence: GenerationEvidence,
): string {
  const provenance = evidence.trace.authoringProvenance.map((item) => {
    if (item.location === null) return item;
    const relative = path.isAbsolute(item.location.path)
      ? path.relative(path.resolve(root), item.location.path)
      : item.location.path;
    if (
      !relative ||
      relative === ".." ||
      relative.startsWith(`..${path.sep}`) ||
      path.isAbsolute(relative) ||
      /^[A-Za-z]:/.test(relative)
    )
      return new AuthoringSourceProvenance(item.ref, null, false);
    return new AuthoringSourceProvenance(
      item.ref,
      new AuthoringSourceLocation(
        relative.split(path.sep).join("/"),
        item.location.line,
        item.location.column,
      ),
      item.available,
    );
  });
  const trace = evidence.trace;
  return JSON.stringify(
    generationEvidencePayload(
      new GenerationEvidence(
        evidence.version,
        new GenerationTrace(
          trace.version,
          trace.nodes,
          trace.artifacts,
          trace.semanticRecords,
          provenance,
          trace.replay,
          trace.metrics,
          trace.valuesRedacted,
        ),
        evidence.artifacts,
      ),
    ),
  );
}

export function evidencePackNames(
  evidence: GenerationEvidence,
): readonly string[] {
  return evidence.trace.replay
    .filter((item) => item.kind === "pack")
    .map((item) => item.subject);
}
