import {
  ContextCatalog,
  ContextFieldInfo,
  ContextPathError,
  ContextPathInfo,
  ContextPathResult,
  ContextRootInfo,
  ContextTypeInfo,
} from "#root/src/contracts/context.js";

type Wire = Record<string, unknown>;

function object(value: unknown, field: string): Wire {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new TypeError(`${field} must be an object`);
  }
  return value as Wire;
}

function only(value: Wire, allowed: readonly string[], field: string): void {
  const extra = Object.keys(value).filter((key) => !allowed.includes(key));
  if (extra.length > 0)
    throw new TypeError(`${field} has unknown fields: ${extra.join(", ")}`);
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string")
    throw new TypeError(`${field} must be a string`);
  return value;
}

function nullableText(value: unknown, field: string): string | null {
  return value === null || value === undefined ? null : text(value, field);
}

function texts(value: unknown, field: string): string[] {
  if (!Array.isArray(value)) throw new TypeError(`${field} must be an array`);
  return value.map((item, index) => text(item, `${field}[${index}]`));
}

function bool(value: unknown, field: string): boolean {
  if (typeof value !== "boolean")
    throw new TypeError(`${field} must be a boolean`);
  return value;
}

function parseField(value: unknown, field: string): ContextFieldInfo {
  const data = object(value, field);
  only(
    data,
    [
      "name",
      "cardinality",
      "required",
      "ordering",
      "source",
      "provider",
      "composition",
      "targets",
    ],
    field,
  );
  const cardinality = text(data.cardinality, `${field}.cardinality`);
  if (!["one", "optional", "collection", "named-map"].includes(cardinality)) {
    throw new TypeError(`${field}.cardinality is invalid`);
  }
  return new ContextFieldInfo(
    text(data.name, `${field}.name`),
    cardinality as ContextFieldInfo["cardinality"],
    bool(data.required, `${field}.required`),
    text(data.ordering, `${field}.ordering`),
    text(data.source, `${field}.source`),
    text(data.provider, `${field}.provider`),
    text(data.composition, `${field}.composition`),
    texts(data.targets, `${field}.targets`),
  );
}

function parseRoot(value: unknown, field: string): ContextRootInfo {
  const data = object(value, field);
  only(
    data,
    ["path", "kind", "context_type", "collection", "subject", "availability"],
    field,
  );
  const kind = text(data.kind, `${field}.kind`);
  if (kind !== "subject" && kind !== "metadata")
    throw new TypeError(`${field}.kind is invalid`);
  return new ContextRootInfo(
    text(data.path, `${field}.path`),
    kind,
    text(data.context_type, `${field}.context_type`),
    bool(data.collection, `${field}.collection`),
    nullableText(data.subject, `${field}.subject`),
    texts(data.availability, `${field}.availability`),
  );
}

export function parseContextCatalogText(raw: string): ContextCatalog {
  const data = object(JSON.parse(raw), "context catalog");
  only(data, ["version", "roots", "types"], "context catalog");
  if (data.version !== "dryv.context/v1alpha1")
    throw new TypeError("unsupported context catalog version");
  if (!Array.isArray(data.roots) || !Array.isArray(data.types)) {
    throw new TypeError("context catalog roots and types must be arrays");
  }
  return new ContextCatalog(
    "dryv.context/v1alpha1",
    data.roots.map((item, index) => parseRoot(item, `roots[${index}]`)),
    data.types.map((item, index) => {
      const field = `types[${index}]`;
      const type = object(item, field);
      only(
        type,
        [
          "key",
          "kind",
          "source",
          "provider",
          "fields",
          "variants",
          "named_map_key_policy",
        ],
        field,
      );
      if (!Array.isArray(type.fields))
        throw new TypeError(`${field}.fields must be an array`);
      return new ContextTypeInfo(
        text(type.key, `${field}.key`),
        text(type.kind, `${field}.kind`),
        text(type.source, `${field}.source`),
        text(type.provider, `${field}.provider`),
        type.fields.map((entry, position) =>
          parseField(entry, `${field}.fields[${position}]`),
        ),
        texts(type.variants, `${field}.variants`),
        nullableText(
          type.named_map_key_policy,
          `${field}.named_map_key_policy`,
        ),
      );
    }),
  );
}

export function parseContextPathResultText(raw: string): ContextPathResult {
  const data = object(JSON.parse(raw), "context path result");
  only(data, ["info", "error"], "context path result");
  let info: ContextPathInfo | null = null;
  if (data.info !== null && data.info !== undefined) {
    const value = object(data.info, "info");
    only(value, ["path", "root", "field", "targets", "named_map_key"], "info");
    info = new ContextPathInfo(
      text(value.path, "info.path"),
      parseRoot(value.root, "info.root"),
      value.field === null || value.field === undefined
        ? null
        : parseField(value.field, "info.field"),
      texts(value.targets, "info.targets"),
      bool(value.named_map_key, "info.named_map_key"),
    );
  }
  let error: ContextPathError | null = null;
  if (data.error !== null && data.error !== undefined) {
    const value = object(data.error, "error");
    only(value, ["code", "path", "message"], "error");
    error = new ContextPathError(
      text(value.code, "error.code"),
      text(value.path, "error.path"),
      text(value.message, "error.message"),
    );
  }
  if ((info === null) === (error === null))
    throw new TypeError("context path result needs info or error");
  return new ContextPathResult(info, error);
}
