import type { GenerationEvidence } from "#root/src/contracts/api.js";
import type {
  PlannedArtifact,
  PlannedArtifactTrace,
} from "#root/src/contracts/foundation.js";

interface WirePlannedArtifactTrace {
  readonly pack_activation: string;
  readonly pack_key: string;
  readonly template: string | null;
  readonly selection: string | null;
  readonly source: string;
  readonly output_name: string | null;
  readonly output_path: readonly string[];
  readonly renderer_extension: string | null;
}
interface WirePlannedArtifact
  extends Omit<PlannedArtifact, "packKey" | "trace"> {
  readonly pack_key: string;
  readonly trace: WirePlannedArtifactTrace;
}
export interface WireGenerationEvidence
  extends Omit<GenerationEvidence, "artifacts"> {
  readonly artifacts: readonly WirePlannedArtifact[];
}

function plannedTracePayload(
  trace: PlannedArtifactTrace,
): WirePlannedArtifactTrace {
  return {
    pack_activation: trace.packActivation,
    pack_key: trace.packKey,
    template: trace.template,
    selection: trace.selection,
    source: trace.source,
    output_name: trace.outputName,
    output_path: trace.outputPath,
    renderer_extension: trace.rendererExtension,
  };
}

/** Preserve canonical contract spelling when persisting or sending client models. */
export function generationEvidencePayload(
  evidence: GenerationEvidence,
): WireGenerationEvidence {
  return {
    version: evidence.version,
    trace: evidence.trace,
    artifacts: evidence.artifacts.map((artifact) => {
      const { packKey, trace, ...fields } = artifact;
      return {
        ...fields,
        pack_key: packKey,
        trace: plannedTracePayload(trace),
      };
    }),
  };
}
