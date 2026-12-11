/**
 * Read-only context discovery results. The engine derives them from its registries;
 * the CLI only parses and presents them.
 */
export class ContextFieldInfo {
  constructor(
    readonly name: string,
    readonly cardinality: "one" | "optional" | "collection" | "named-map",
    readonly required: boolean,
    readonly ordering: string,
    readonly source: string,
    readonly provider: string,
    readonly composition: string,
    readonly targets: readonly string[],
  ) {
    Object.freeze(this);
  }
}

export class ContextTypeInfo {
  constructor(
    readonly key: string,
    readonly kind: string,
    readonly source: string,
    readonly provider: string,
    readonly fields: readonly ContextFieldInfo[],
    readonly variants: readonly string[],
    readonly namedMapKeyPolicy: string | null,
  ) {
    Object.freeze(this);
  }
}

export class ContextRootInfo {
  constructor(
    readonly path: string,
    readonly kind: "subject" | "metadata",
    readonly contextType: string,
    readonly collection: boolean,
    readonly subject: string | null,
    readonly availability: readonly string[],
  ) {
    Object.freeze(this);
  }
}

export class ContextCatalog {
  constructor(
    readonly version: "dryv.context/v1alpha1",
    readonly roots: readonly ContextRootInfo[],
    readonly types: readonly ContextTypeInfo[],
  ) {
    Object.freeze(this);
  }
}

export class ContextPathInfo {
  constructor(
    readonly path: string,
    readonly root: ContextRootInfo,
    readonly field: ContextFieldInfo | null,
    readonly targets: readonly string[],
    readonly namedMapKey: boolean,
  ) {
    Object.freeze(this);
  }
}

export class ContextPathError {
  constructor(
    readonly code: string,
    readonly path: string,
    readonly message: string,
  ) {
    Object.freeze(this);
  }
}

export class ContextPathResult {
  constructor(
    readonly info: ContextPathInfo | null,
    readonly error: ContextPathError | null,
  ) {
    Object.freeze(this);
  }
}
