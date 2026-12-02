import type { ScopeFacetsState } from "#/contracts/index";

export interface ScopeFacetsInput {
  readonly http?: {
    readonly root: string;
  };
  /** Storage defaults for the persisted schemas this scope owns. */
  readonly storage?: {
    readonly namespace?: string;
    readonly store?: string;
  };
}

function httpRoot(value: string): string {
  if (!value) throw new TypeError("HTTP scope root must not be empty");
  if (!value.startsWith("/")) {
    throw new TypeError("HTTP scope root must start with '/'");
  }
  if (value.includes("?") || value.includes("#")) {
    throw new TypeError(
      "HTTP scope root must not contain query or fragment syntax",
    );
  }
  if (value !== "/" && value.endsWith("/")) {
    throw new TypeError(
      "HTTP scope root must not end with '/' unless it is the root path",
    );
  }
  if (value.includes("//")) {
    throw new TypeError("HTTP scope root must not contain empty path segments");
  }
  return value;
}

export function normalizeScopeFacets(
  value: ScopeFacetsInput,
): ScopeFacetsState {
  if (value.http === undefined && value.storage === undefined) {
    throw new TypeError("scope facets require http or storage");
  }
  if (
    value.storage !== undefined &&
    value.storage.namespace !== undefined &&
    !/^[A-Za-z][A-Za-z0-9_]*$/.test(value.storage.namespace)
  ) {
    throw new TypeError(
      "storage namespace must start with a letter and use letters, digits or _",
    );
  }
  return {
    ...(value.http === undefined
      ? {}
      : { http: { root: httpRoot(value.http.root) } }),
    ...(value.storage === undefined
      ? {}
      : {
          storage: {
            ...(value.storage.namespace === undefined
              ? {}
              : { namespace: value.storage.namespace }),
            ...(value.storage.store === undefined
              ? {}
              : { store: value.storage.store }),
          },
        }),
  };
}

export function isScopeFacetsInput(value: unknown): value is ScopeFacetsInput {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return false;
  }
  if (!("http" in value) && !("storage" in value)) return false;
  if ("http" in value) {
    const http = value.http;
    if (
      typeof http !== "object" ||
      http === null ||
      Array.isArray(http) ||
      "kind" in http ||
      !("root" in http) ||
      typeof http.root !== "string"
    ) {
      return false;
    }
  }
  if ("storage" in value) {
    const storage = value.storage;
    if (
      typeof storage !== "object" ||
      storage === null ||
      (!("namespace" in storage) && !("store" in storage)) ||
      ("namespace" in storage && typeof storage.namespace !== "string") ||
      ("store" in storage && typeof storage.store !== "string")
    ) {
      return false;
    }
  }
  return true;
}
