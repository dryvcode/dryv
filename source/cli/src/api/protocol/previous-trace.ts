import {
  ArtifactGenerationTrace,
  GenerationTrace,
} from "#root/src/contracts/api.js";

/**
 * The previous trace as the Engine needs it to explain what changed.
 *
 * Change analysis reads each artifact's id, path, determinants and the semantic references of its context
 * values, plus the trace's semantic records. It never reads which context paths were requested or
 * materialized, and a context value without semantic references cannot link an artifact to a changed record.
 * Those make up most of a large trace (tens of megabytes), so they are left out of what is sent back; the
 * analysis result is the same. The stored evidence on disk stays complete.
 */
export function slimPreviousTrace(trace: GenerationTrace): GenerationTrace {
  return new GenerationTrace(
    trace.version,
    trace.nodes,
    trace.artifacts.map(
      (artifact) =>
        new ArtifactGenerationTrace(
          artifact.artifact,
          artifact.path,
          artifact.nodeIds,
          [],
          [],
          [],
          artifact.context.filter((value) => value.semanticRefs.length > 0),
          artifact.determinants,
          artifact.source,
        ),
    ),
    trace.semanticRecords,
    trace.authoringProvenance,
    trace.replay,
    trace.metrics,
    trace.valuesRedacted,
  );
}
