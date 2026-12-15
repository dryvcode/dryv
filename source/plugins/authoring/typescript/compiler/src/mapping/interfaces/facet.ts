import type {
  FacetState,
  HttpCredentialState,
  HttpInputState,
  RepresentationState,
} from "@dryvcode/author";
import type { JsonObject, JsonValue } from "#/protocol/contracts";
import type { RegistryIndex } from "#/mapping/context/resolver";
import { operationPortRef, ref } from "#/mapping/shared";

function credential(value: HttpCredentialState): JsonObject {
  return {
    kind: value.kind,
    ...(value.name === undefined ? {} : { name: value.name }),
    ...(value.maxAge === undefined ? {} : { max_age: value.maxAge }),
    ...(value.sameSite === undefined ? {} : { same_site: value.sameSite }),
  };
}

function representation(value: RepresentationState): JsonObject {
  return {
    kind: value.kind,
    ...(value.mediaType === undefined ? {} : { media_type: value.mediaType }),
  };
}

function input(value: HttpInputState): JsonObject {
  if (value.kind === "body") {
    return {
      kind: "body",
      representation: representation(value.representation),
    };
  }
  const exposed = "exposed" in value && value.exposed ? { exposed: true } : {};
  if (value.kind === "query-object") {
    return { kind: "query-object", ...exposed };
  }
  return { kind: value.kind, name: value.name, ...exposed };
}

export function compileFacet(
  exposure: FacetState,
  resolver: RegistryIndex,
): JsonObject {
  // The facet's key on the Operation is its kind, so the canonical facet has no kind field.
  const result: Record<string, JsonValue> = {};
  if (exposure.description !== undefined) {
    result.description = exposure.description;
  }

  switch (exposure.kind) {
    case "http":
      result.method = exposure.method;
      result.path = exposure.path;
      result.inputs = exposure.inputs.map((item) => ({
        port: operationPortRef(item.port, resolver),
        source: input(item.source),
      }));
      result.outputs = exposure.outputs.map((item) => ({
        port: operationPortRef(item.port, resolver),
        response: {
          status: item.response.status,
          representations: item.response.representations.map(representation),
          ...(item.response.exclude === undefined ||
          item.response.exclude.length === 0
            ? {}
            : { exclude: [...item.response.exclude] }),
          ...(item.response.headers === undefined ||
          item.response.headers.length === 0
            ? {}
            : {
                headers: item.response.headers.map((header) => ({
                  name: header.name,
                  ...(header.value === undefined
                    ? {}
                    : { value: header.value }),
                  ...(header.field === undefined
                    ? {}
                    : { field: header.field }),
                })),
              }),
        },
      }));
      if (exposure.auth !== undefined) {
        result.auth = exposure.auth.map(credential);
      }
      if (exposure.issue !== undefined) {
        result.issue = exposure.issue.map((item) => ({
          cookie: credential(item.cookie),
          field: item.field,
        }));
      }
      if (exposure.clear !== undefined) {
        result.clear = exposure.clear.map(credential);
      }
      if (exposure.origin !== undefined) result.origin = exposure.origin;
      result.failures = exposure.failures.map((item) => ({
        failure: ref(resolver.pointer(item.failure, "failure")),
        status: item.status,
        ...(item.representation === undefined
          ? {}
          : { representation: representation(item.representation) }),
      }));
      break;
    case "websocket":
      result.path = exposure.path;
      break;
    case "rpc":
      if (exposure.method !== undefined) result.method = exposure.method;
      break;
    case "schedule":
      result.schedule =
        exposure.schedule.kind === "interval"
          ? {
              kind: "interval",
              every: { seconds: exposure.schedule.every.seconds },
            }
          : {
              kind: "daily",
              hour: exposure.schedule.hour,
              minute: exposure.schedule.minute,
              time_zone: exposure.schedule.timezone,
            };
      break;
  }
  return result;
}
