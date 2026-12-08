import {
  API_PROTOCOL_VERSION,
  type GenerationEvidence,
} from "#root/src/contracts/api.js";
import {
  type EngineOperation,
  EngineRequest,
} from "#root/src/contracts/foundation.js";
import { contentDigest } from "#root/src/workspace/state.js";
import { slimPreviousTrace } from "./previous-trace.js";

interface WireVirtualFile {
  kind: "text";
  path: string;
  content?: string;
  digest?: string;
}

interface WireEngineRequest {
  contract_version: string;
  operation: EngineOperation;
  request_id: string;
  project: {
    entrypoint: "dryv.yaml";
    workspace: {
      files: WireVirtualFile[];
    };
  };
  previous_trace?: GenerationEvidence["trace"];
}

interface WireGenerationStart {
  type: "generation.start";
  api_version: typeof API_PROTOCOL_VERSION;
  request: WireEngineRequest;
  /** The CLI reads the trace from `evidence`, so the Engine need not send it a second time. */
  options: {
    omit_completion_trace: true;
    path_table: true;
    stream_artifacts: true;
  };
}

function wireEngineRequest(
  request: EngineRequest,
  operation: EngineOperation,
  contentMode: "inline" | "digest",
  previousEvidence: GenerationEvidence | null = null,
): WireEngineRequest {
  if (!(request instanceof EngineRequest))
    throw new TypeError("request must be EngineRequest");
  return {
    contract_version: request.contractVersion,
    operation,
    request_id: request.requestId,
    project: {
      entrypoint: "dryv.yaml",
      workspace: {
        files: request.files.map((file) => ({
          kind: "text",
          path: file.path,
          ...(contentMode === "inline"
            ? { content: file.content }
            : { digest: contentDigest(file.content) }),
        })),
      },
    },
    ...(operation === "generate" && previousEvidence !== null
      ? { previous_trace: slimPreviousTrace(previousEvidence.trace) }
      : {}),
  };
}

export function encodeEngineRequest(
  request: EngineRequest,
  operation: "validate" | "plan",
  contentMode: "inline" | "digest" = "inline",
): string {
  return JSON.stringify(wireEngineRequest(request, operation, contentMode));
}

export function encodeGenerationStart(
  request: EngineRequest,
  contentMode: "inline" | "digest" = "inline",
  previousEvidence: GenerationEvidence | null = null,
): string {
  const payload: WireGenerationStart = {
    type: "generation.start",
    api_version: API_PROTOCOL_VERSION,
    request: wireEngineRequest(
      request,
      "generate",
      contentMode,
      previousEvidence,
    ),
    options: {
      omit_completion_trace: true,
      path_table: true,
      stream_artifacts: true,
    },
  };
  return JSON.stringify(payload);
}
