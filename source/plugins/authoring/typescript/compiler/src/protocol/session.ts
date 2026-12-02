import { createHash } from "node:crypto";
import path from "node:path";

import { validateAuthorCompatibility } from "#/validation/compatibility";
import { CompilerError } from "#/errors";
import { inspectEnvironment } from "#/execution/environment";
import { loadAuthorState } from "#/execution/loader";
import { recordsFromState } from "#/mapping/document";
import {
  AUTHOR_COMPATIBILITY,
  AUTHOR_REPRESENTATION,
  COMPILER_VERSION,
  SUPPORTED_AUTHORING_PROTOCOLS,
  SUPPORTED_RUNTIME_IR_VERSIONS,
} from "#/version";
import type {
  CompileRequest,
  ProtocolSourceLocation,
  ServerMessage,
} from "#/protocol/contracts";
import { encodeRecordForDigest } from "#/protocol/encoding";

export interface CancellationToken {
  cancelled: boolean;
}

export type MessageSink = (message: ServerMessage) => void;

function selectVersion(
  requested: readonly string[],
  supported: readonly string[],
  family: string,
): string {
  for (const version of requested) {
    if (supported.includes(version)) return version;
  }
  throw new CompilerError(
    "PROTOCOL_NEGOTIATION_ERROR",
    `no compatible ${family}; requested ${JSON.stringify(requested)}, supported ${JSON.stringify(supported)}`,
  );
}

function failure(
  request: CompileRequest,
  emit: MessageSink,
  error: unknown,
  source: ProtocolSourceLocation,
): void {
  const code =
    error instanceof CompilerError
      ? error.code
      : "TYPESCRIPT_AUTHORING_EXECUTION_ERROR";
  const message =
    error instanceof Error ? error.message || error.name : String(error);
  emit({
    type: "diagnostic",
    session_id: request.session_id,
    severity: "error",
    code,
    message,
    source,
  });
  emit({
    type: "error",
    session_id: request.session_id,
    code,
    message,
    source,
  });
}

function cancelled(
  request: CompileRequest,
  emit: MessageSink,
  token: CancellationToken,
): boolean {
  if (!token.cancelled) return false;
  emit({
    type: "cancelled",
    session_id: request.session_id,
    message: "authoring compilation cancelled",
  });
  return true;
}

export async function streamCompile(
  request: CompileRequest,
  emit: MessageSink,
  token: CancellationToken = { cancelled: false },
): Promise<boolean> {
  const resolvedEntrypoint = path.resolve(request.entrypoint);
  const source: ProtocolSourceLocation = { path: resolvedEntrypoint };
  try {
    const environment = await inspectEnvironment(resolvedEntrypoint);
    emit({
      type: "provider-hello",
      compiler_id: "dryv.typescript",
      compiler_version: COMPILER_VERSION,
      author_version: environment.authorVersion ?? "unknown",
      author_compatibility: AUTHOR_COMPATIBILITY,
      author_representation:
        environment.authorRepresentation ?? AUTHOR_REPRESENTATION,
      protocol_versions: SUPPORTED_AUTHORING_PROTOCOLS,
      runtime_ir_versions: SUPPORTED_RUNTIME_IR_VERSIONS,
    });
    if (cancelled(request, emit, token)) return false;
    if (environment.status !== "READY") {
      throw new CompilerError(
        environment.status,
        environment.message ?? "TypeScript authoring environment is not ready",
      );
    }
    const protocolVersion = selectVersion(
      request.protocol_versions,
      SUPPORTED_AUTHORING_PROTOCOLS,
      "Dryv Authoring Protocol version",
    );
    const runtimeIRVersion = selectVersion(
      request.runtime_ir_versions,
      SUPPORTED_RUNTIME_IR_VERSIONS,
      "Runtime IR version",
    );
    const state = await loadAuthorState(resolvedEntrypoint);
    validateAuthorCompatibility(
      state.authorVersion,
      state.representationVersion,
    );
    if (cancelled(request, emit, token)) return false;
    const records = recordsFromState(state, resolvedEntrypoint);
    emit({
      type: "begin",
      session_id: request.session_id,
      protocol_version: protocolVersion,
      runtime_ir_version: runtimeIRVersion,
      document_key: state.key,
      author_version: state.authorVersion,
      compiler_version: COMPILER_VERSION,
      author_representation: state.representationVersion,
      source,
    });
    const digest = createHash("sha256");
    digest.update(runtimeIRVersion, "utf8");
    digest.update("\n");
    digest.update(state.key, "utf8");
    digest.update("\n");
    let seq = 0;
    for (
      let offset = 0;
      offset < records.length;
      offset += request.batch_size
    ) {
      if (cancelled(request, emit, token)) return false;
      const batch = records.slice(offset, offset + request.batch_size);
      for (const record of batch) {
        digest.update(encodeRecordForDigest(record));
        digest.update("\n");
      }
      seq += 1;
      emit({
        type: "batch",
        session_id: request.session_id,
        seq,
        items: batch,
      });
    }
    emit({
      type: "end",
      session_id: request.session_id,
      seq: seq + 1,
      item_count: records.length,
      digest: `sha256:${digest.digest("hex")}`,
    });
    return true;
  } catch (error: unknown) {
    failure(request, emit, error, source);
    return false;
  }
}
