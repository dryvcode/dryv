import { expect, test } from "bun:test";
import { analyze, renderSnapshot } from "#root/src/rendering/analysis.js";
import {
  digest,
  parseSnapshot,
  type Snapshot,
} from "#root/src/protocol/analysis.js";

function snapshot(
  content: string,
  extras: readonly { source: string; content: string }[] = [],
  no_escape = true,
): Snapshot {
  return parseSnapshot(
    {
      version: "dryv.templates/v1alpha1",
      vocabulary: "dryv.context/v1alpha1",
      provider: {
        name: "mustache",
        version: "0.0.0",
        analysis: true,
        strict: true,
        hermetic: true,
        helpers_version: "builtin-v1",
      },
      configuration: {
        no_escape,
        autoescape: false,
        trim_blocks: false,
        lstrip_blocks: false,
        keep_trailing_newline: false,
        output_escape: "none",
      },
      root: "root",
      resources: [{ source: "root", content }, ...extras]
        .map((r) => ({ ...r, digest: digest(r.content) }))
        .sort((a, b) => (a.source < b.source ? -1 : 1)),
    },
    "mustache",
  );
}

test("top-level names are exact and a section takes its subtree", () => {
  const result = analyze(
    snapshot(
      "{{schema.name.pascal}}{{#schema.fields}}{{name.camel}} {{file.symbol}}{{/schema.fields}}",
    ),
  );
  expect(result.requirements.exact.map((r) => r.path)).toEqual([
    "file.symbol",
    "schema.name.pascal",
  ]);
  expect(result.requirements.subtree.map((r) => r.path)).toEqual([
    "schema.fields",
  ]);
});

test("renders sections and partials, escaping only when asked", () => {
  const context = { schema: { fields: [{ name: "a<" }, { name: "b" }] } };
  const template = "{{#schema.fields}}{{> item}};{{/schema.fields}}";
  const item = { source: "item", content: "{{name}}" };
  expect(renderSnapshot(snapshot(template, [item]), context)).toBe("a<;b;");
  expect(renderSnapshot(snapshot(template, [item], false), context)).toBe(
    "a&lt;;b;",
  );
});

test("a missing name, a partial cycle and an unknown root are errors", () => {
  expect(() =>
    renderSnapshot(snapshot("{{schema.name}}"), { schema: {} }),
  ).toThrow("not in the context");
  expect(() =>
    analyze(
      snapshot("{{> shared}}", [{ source: "shared", content: "{{> shared}}" }]),
    ),
  ).toThrow("cycle");
  expect(() => analyze(snapshot("{{nope}}"))).toThrow("unknown context root");
});
