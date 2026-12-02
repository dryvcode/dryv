export {
  validateAuthorCompatibility,
  satisfiesVersion,
} from "#/validation/compatibility";
export { CompilerError, ErrorCode } from "#/errors";
export { recordsFromState } from "#/mapping/document";
export {
  encodeMessage,
  encodeRecordForDigest,
  stableJson,
} from "#/protocol/encoding";
export { parseClientMessage } from "#/protocol/parsing";
export { streamCompile } from "#/protocol/session";
export {
  AUTHOR_COMPATIBILITY,
  AUTHOR_REPRESENTATION,
  COMPILER_VERSION,
  SUPPORTED_AUTHORING_PROTOCOLS,
  SUPPORTED_RUNTIME_IR_VERSIONS,
} from "#/version";
