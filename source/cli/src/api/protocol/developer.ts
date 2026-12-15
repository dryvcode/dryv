import { ActionInvocation, ResolvedAction } from "#root/src/contracts/api.js";
import type {
  AuthorDeveloperResult,
  AuthorDeveloperTestResult,
  PackDeveloperResult,
  PackDeveloperSelection,
  PackDeveloperTestResult,
} from "#root/src/contracts/developer.js";
import {
  Diagnostic,
  type DiagnosticSeverity,
  SourceLocation,
} from "#root/src/contracts/foundation.js";

type UnknownObject = Record<string, unknown>;

function object(value: unknown, field: string): UnknownObject {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new TypeError(`${field} must be an object`);
  }
  return value as UnknownObject;
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string" || value.trim() === "") {
    throw new TypeError(`${field} must be a non-empty string`);
  }
  return value;
}

function nullableText(value: unknown, field: string): string | null {
  if (value === null || value === undefined) return null;
  return text(value, field);
}

function nullableBoolean(value: unknown, field: string): boolean | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "boolean")
    throw new TypeError(`${field} must be a boolean or null`);
  return value;
}

function nullableInteger(value: unknown, field: string): number | null {
  if (value === null || value === undefined) return null;
  return integer(value, field);
}

function integer(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
    throw new TypeError(`${field} must be a non-negative integer`);
  }
  return value;
}

function textArray(value: unknown, field: string): string[] {
  if (!Array.isArray(value)) throw new TypeError(`${field} must be an array`);
  return value.map((item, index) => text(item, `${field}[${index}]`));
}

function diagnostic(value: unknown, field: string): Diagnostic {
  const data = object(value, field);
  const severity = text(
    data.severity,
    `${field}.severity`,
  ) as DiagnosticSeverity;
  if (!["info", "warning", "error"].includes(severity)) {
    throw new TypeError(`${field}.severity is invalid`);
  }
  let location: SourceLocation | null = null;
  if (data.location !== null && data.location !== undefined) {
    const raw = object(data.location, `${field}.location`);
    const line =
      raw.line === null || raw.line === undefined ? null : Number(raw.line);
    const column =
      raw.column === null || raw.column === undefined
        ? null
        : Number(raw.column);
    location = new SourceLocation(
      text(raw.path, `${field}.location.path`),
      line,
      column,
    );
  }
  return new Diagnostic(
    severity,
    text(data.code, `${field}.code`),
    text(data.message, `${field}.message`),
    text(data.source, `${field}.source`),
    location,
  );
}

function diagnostics(value: unknown): Diagnostic[] {
  if (!Array.isArray(value))
    throw new TypeError("diagnostics must be an array");
  return value.map((item, index) => diagnostic(item, `diagnostics[${index}]`));
}

function parseJson(raw: string, field: string): UnknownObject {
  try {
    return object(JSON.parse(raw) as unknown, field);
  } catch (error: unknown) {
    if (error instanceof TypeError) throw error;
    throw new TypeError(`${field} must be valid JSON`, { cause: error });
  }
}

function parsePackBase(data: UnknownObject): PackDeveloperResult {
  if (typeof data.valid !== "boolean")
    throw new TypeError("pack developer valid must be boolean");
  return {
    requestId: text(data.request_id, "request_id"),
    valid: data.valid,
    packKey: nullableText(data.pack_key, "pack_key"),
    scenario: text(data.scenario, "scenario"),
    source: nullableText(data.source, "source"),
    fileCount: integer(data.file_count ?? 0, "file_count"),
    rawFileCount: integer(data.raw_file_count ?? 0, "raw_file_count"),
    renderedFileCount: integer(
      data.rendered_file_count ?? 0,
      "rendered_file_count",
    ),
    ignoredFileCount: integer(
      data.ignored_file_count ?? 0,
      "ignored_file_count",
    ),
    plannedArtifactCount: integer(
      data.planned_artifact_count ?? 0,
      "planned_artifact_count",
    ),
    sourceByteCount: integer(data.source_byte_count ?? 0, "source_byte_count"),
    resources: Object.freeze(
      (Array.isArray(data.resources) ? data.resources : []).map(
        (item, index) => {
          const resource = object(item, `resources[${index}]`);
          const mode = text(resource.mode, `resources[${index}].mode`);
          const kind = text(resource.kind, `resources[${index}].kind`);
          const ownership = text(
            resource.ownership,
            `resources[${index}].ownership`,
          );
          if (mode !== "raw" && mode !== "rendered")
            throw new TypeError("pack resource mode is invalid");
          if (kind !== "text" && kind !== "binary")
            throw new TypeError("pack resource kind is invalid");
          if (ownership !== "managed" && ownership !== "scaffold")
            throw new TypeError("pack resource ownership is invalid");
          return Object.freeze({
            path: text(resource.path, `resources[${index}].path`),
            outputPath: text(
              resource.output_path,
              `resources[${index}].output_path`,
            ),
            template: nullableText(
              resource.template,
              `resources[${index}].template`,
            ),
            mode,
            renderer: nullableText(
              resource.renderer,
              `resources[${index}].renderer`,
            ),
            rendererExtension: nullableText(
              resource.renderer_extension,
              `resources[${index}].renderer_extension`,
            ),
            kind,
            ownership,
            byteLength: integer(
              resource.byte_length ?? 0,
              `resources[${index}].byte_length`,
            ),
          });
        },
      ),
    ),
    ignoredResources: Object.freeze(
      (Array.isArray(data.ignored_resources) ? data.ignored_resources : []).map(
        (item, index) => {
          const resource = object(item, `ignored_resources[${index}]`);
          return Object.freeze({
            path: text(resource.path, `ignored_resources[${index}].path`),
            reason: text(resource.reason, `ignored_resources[${index}].reason`),
          });
        },
      ),
    ),
    plugins: Object.freeze(
      (Array.isArray(data.plugins) ? data.plugins : []).map((item, index) => {
        const plugin = object(item, `plugins[${index}]`);
        return Object.freeze({
          name: text(plugin.name, `plugins[${index}].name`),
          version: nullableText(plugin.version, `plugins[${index}].version`),
          extensions: Object.freeze(
            textArray(plugin.extensions ?? [], `plugins[${index}].extensions`),
          ),
        });
      }),
    ),
    executables: Object.freeze(
      textArray(data.executables ?? [], "executables"),
    ),
    selections: Object.freeze(
      (Array.isArray(data.selections) ? data.selections : []).map(selection),
    ),
    diagnostics: Object.freeze(diagnostics(data.diagnostics ?? [])),
  };
}

function selection(value: unknown, index: number): PackDeveloperSelection {
  const field = `selections[${index}]`;
  const data = object(value, field);
  const subjects = Array.isArray(data.subjects) ? data.subjects : [];
  return Object.freeze({
    key: text(data.key, `${field}.key`),
    subject: text(data.subject, `${field}.subject`),
    scope: text(data.scope, `${field}.scope`),
    templates: Object.freeze(
      textArray(data.templates ?? [], `${field}.templates`),
    ),
    contextRoots: Object.freeze(
      textArray(data.context_roots ?? [], `${field}.context_roots`),
    ),
    subjects: Object.freeze(
      subjects.map((item, position) => {
        const at = `${field}.subjects[${position}]`;
        const subject = object(item, at);
        return Object.freeze({
          ref: text(subject.ref, `${at}.ref`),
          matched: subject.matched === true,
          failedPredicate: nullableText(
            subject.failed_predicate,
            `${at}.failed_predicate`,
          ),
        });
      }),
    ),
  });
}

export function parsePackDeveloperResultText(raw: string): PackDeveloperResult {
  return Object.freeze(parsePackBase(parseJson(raw, "pack developer result")));
}

function parseActionInvocation(
  value: unknown,
  field: string,
): ActionInvocation {
  const data = object(value, field);
  const argv = textArray(data.argv, `${field}.argv`);
  const scope =
    data.scope === null || data.scope === undefined
      ? null
      : text(data.scope, `${field}.scope`);
  if (scope !== null && scope !== "runtime" && scope !== "dev") {
    throw new TypeError(`${field}.scope must be runtime, dev, or null`);
  }
  if (typeof data.optional !== "boolean") {
    throw new TypeError(`${field}.optional must be boolean`);
  }
  return new ActionInvocation(argv, scope, data.optional);
}

function parseResolvedAction(value: unknown, field: string): ResolvedAction {
  const data = object(value, field);
  const stage = text(data.stage, `${field}.stage`);
  if (stage !== "files" && stage !== "final") {
    throw new TypeError(`${field}.stage must be files or final`);
  }
  const invocations = Array.isArray(data.invocations) ? data.invocations : [];
  return new ResolvedAction(
    text(data.id, `${field}.id`),
    stage,
    text(data.destination, `${field}.destination`),
    text(data.directory, `${field}.directory`),
    textArray(data.origins ?? [], `${field}.origins`),
    nullableText(data.candidate, `${field}.candidate`),
    textArray(data.files ?? [], `${field}.files`),
    invocations.map((item, index) =>
      parseActionInvocation(item, `${field}.invocations[${index}]`),
    ),
  );
}

export function parsePackDeveloperTestResultText(
  raw: string,
): PackDeveloperTestResult {
  const data = parseJson(raw, "pack developer test result");
  const artifacts = Array.isArray(data.artifacts) ? data.artifacts : [];
  const actions = Array.isArray(data.actions) ? data.actions : [];
  return Object.freeze({
    ...parsePackBase(data),
    generatedArtifactCount: integer(
      data.generated_artifact_count ?? 0,
      "generated_artifact_count",
    ),
    resolvedActionCount: integer(
      data.resolved_action_count ?? 0,
      "resolved_action_count",
    ),
    artifacts: Object.freeze(
      artifacts.map((item, index) => {
        const artifact = object(item, `artifacts[${index}]`);
        const kind = text(artifact.kind, `artifacts[${index}].kind`);
        const ownership = text(
          artifact.ownership,
          `artifacts[${index}].ownership`,
        );
        const encoding = text(
          artifact.encoding,
          `artifacts[${index}].encoding`,
        );
        if (kind !== "text" && kind !== "binary")
          throw new TypeError("pack artifact kind is invalid");
        if (ownership !== "managed" && ownership !== "scaffold")
          throw new TypeError("pack artifact ownership is invalid");
        if (encoding !== "text" && encoding !== "base64")
          throw new TypeError("pack artifact encoding is invalid");
        return Object.freeze({
          id: text(artifact.id, `artifacts[${index}].id`),
          path: text(artifact.path, `artifacts[${index}].path`),
          kind,
          ownership,
          content:
            typeof artifact.content === "string"
              ? artifact.content
              : (() => {
                  throw new TypeError("pack artifact content must be a string");
                })(),
          encoding,
          pack: text(artifact.pack, `artifacts[${index}].pack`),
          artifact: text(artifact.artifact, `artifacts[${index}].artifact`),
          role: text(artifact.role, `artifacts[${index}].role`),
        });
      }),
    ),
    actions: Object.freeze(
      actions.map((item, index) =>
        parseResolvedAction(item, `actions[${index}]`),
      ),
    ),
  });
}

export function parseAuthorDeveloperResultText(
  raw: string,
): AuthorDeveloperResult {
  const data = parseJson(raw, "author developer result");
  if (typeof data.valid !== "boolean")
    throw new TypeError("author developer valid must be boolean");
  return Object.freeze({
    requestId: text(data.request_id, "request_id"),
    valid: data.valid,
    authorId: nullableText(data.author_id, "author_id"),
    version: nullableText(data.version, "version"),
    manifestVersion: nullableInteger(data.manifest_version, "manifest_version"),
    language: nullableText(data.language, "language"),
    languageExtensions: Object.freeze(
      textArray(data.language_extensions ?? [], "language_extensions"),
    ),
    authorEcosystem: nullableText(data.author_ecosystem, "author_ecosystem"),
    authorPackage: nullableText(data.author_package, "author_package"),
    authorVersionRange: nullableText(
      data.author_version_range,
      "author_version_range",
    ),
    compilerEcosystem: nullableText(
      data.compiler_ecosystem,
      "compiler_ecosystem",
    ),
    compilerPackage: nullableText(data.compiler_package, "compiler_package"),
    compilerVersion: nullableText(data.compiler_version, "compiler_version"),
    compilerExecutable: nullableText(
      data.compiler_executable,
      "compiler_executable",
    ),
    compilerAuthorCompatibility: nullableText(
      data.compiler_author_compatibility,
      "compiler_author_compatibility",
    ),
    authoringProtocolVersions: Object.freeze(
      textArray(
        data.authoring_protocol_versions ?? [],
        "authoring_protocol_versions",
      ),
    ),
    runtimeIRVersions: Object.freeze(
      textArray(data.runtime_ir_versions ?? [], "runtime_ir_versions"),
    ),
    executionTransport: nullableText(
      data.execution_transport,
      "execution_transport",
    ),
    executionFraming: nullableText(data.execution_framing, "execution_framing"),
    projectRuntimeRequired: nullableBoolean(
      data.project_runtime_required,
      "project_runtime_required",
    ),
    projectRuntimeDiscovery: nullableText(
      data.project_runtime_discovery,
      "project_runtime_discovery",
    ),
    streaming: nullableBoolean(data.streaming, "streaming"),
    batching: nullableBoolean(data.batching, "batching"),
    sourceLocations: nullableBoolean(data.source_locations, "source_locations"),
    diagnostics: Object.freeze(diagnostics(data.diagnostics ?? [])),
  });
}

export function parseAuthorDeveloperTestResultText(
  raw: string,
): AuthorDeveloperTestResult {
  const data = parseJson(raw, "author developer test result");
  if (typeof data.valid !== "boolean")
    throw new TypeError("author developer test valid must be boolean");
  return Object.freeze({
    requestId: text(data.request_id, "request_id"),
    valid: data.valid,
    scenario: text(data.scenario, "scenario"),
    expectedDigest: text(data.expected_digest, "expected_digest"),
    actualDigest: text(data.actual_digest, "actual_digest"),
    diagnostics: Object.freeze(diagnostics(data.diagnostics ?? [])),
  });
}
