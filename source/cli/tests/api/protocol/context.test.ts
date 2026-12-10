import { expect, test } from "bun:test";

import {
  parseContextCatalogText,
  parseContextPathResultText,
} from "#root/src/api/protocol/context.js";

const root = {
  path: "schema",
  kind: "subject",
  context_type: "schema",
  collection: false,
  subject: "schema",
  availability: ["each"],
};
const field = {
  name: "boolean",
  cardinality: "one",
  required: true,
  ordering: "none",
  source: "derived",
  provider: "derived",
  composition: "local",
  targets: [],
};

test("parses the catalog strictly", () => {
  const catalog = parseContextCatalogText(
    JSON.stringify({
      version: "dryv.context/v1alpha1",
      roots: [root],
      types: [
        {
          key: "semantic-value-classification",
          kind: "object",
          source: "derived",
          provider: "derived",
          fields: [field],
          variants: [],
          named_map_key_policy: null,
        },
      ],
    }),
  );
  expect(catalog.roots[0]?.contextType).toBe("schema");
  expect(catalog.types[0]?.fields[0]?.name).toBe("boolean");
  expect(() =>
    parseContextCatalogText(
      JSON.stringify({
        version: "dryv.context/v1alpha1",
        roots: [],
        types: [],
        extra: 1,
      }),
    ),
  ).toThrow("unknown fields");
  expect(() =>
    parseContextCatalogText(
      JSON.stringify({ version: "v2", roots: [], types: [] }),
    ),
  ).toThrow("version");
});

test("parses path results as info or error, never both", () => {
  const ok = parseContextPathResultText(
    JSON.stringify({
      info: {
        path: "schema.fields[].value.is.boolean",
        root,
        field,
        targets: [],
        named_map_key: false,
      },
      error: null,
    }),
  );
  expect(ok.info?.field?.source).toBe("derived");
  const bad = parseContextPathResultText(
    JSON.stringify({
      info: null,
      error: {
        code: "context.path.field_unknown",
        path: "schema.x",
        message: "'x' is not a field",
      },
    }),
  );
  expect(bad.error?.code).toBe("context.path.field_unknown");
  expect(() =>
    parseContextPathResultText(JSON.stringify({ info: null, error: null })),
  ).toThrow("info or error");
});
