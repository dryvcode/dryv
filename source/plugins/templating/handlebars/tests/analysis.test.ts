import { expect, test } from "bun:test";
import { analyze, renderSnapshot } from "#root/src/rendering/analysis.js";
import {
  digest,
  identity,
  parseSnapshot,
  type Snapshot,
} from "#root/src/protocol/analysis.js";
import { createApp } from "#root/src/server/app.js";

function snapshot(
  content: string,
  extras: readonly { source: string; content: string }[] = [],
): Snapshot {
  return parseSnapshot(
    {
      version: "dryv.templates/v1alpha1",
      vocabulary: "dryv.context/v1alpha1",
      provider: {
        name: "handlebars",
        version: "0.0.0",
        analysis: true,
        strict: true,
        hermetic: true,
        helpers_version: "builtin-v1",
      },
      configuration: {
        no_escape: false,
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
    "handlebars",
  );
}
test("normalizes loop aliases and root access", () => {
  expect(
    analyze(
      snapshot(
        "{{#with schema}}{{#each fields as |f|}}{{f.name.camel}}{{../name.pascal}}{{@root.file.symbol}}{{/each}}{{/with}}",
      ),
    ).requirements.exact.map((r) => r.path),
  ).toEqual([
    "file.symbol",
    "schema",
    "schema.fields",
    "schema.fields[].name.camel",
    "schema.name.pascal",
  ]);
});
test("emits the canonical requirements shared by renderer families", () => {
  const result = analyze(
    snapshot(
      "{{#each schema.fields as |field|}}{{field.name.snake}}{{field.optional}}{{@root.file.symbol}}{{/each}}",
    ),
  );
  expect(result.requirements.exact.map((r) => r.path)).toEqual([
    "file.symbol",
    "schema.fields",
    "schema.fields[].name.snake",
    "schema.fields[].optional",
  ]);
});
test("conditions and dynamic lookup preserve canonical demands", () => {
  const result = analyze(
    snapshot(
      "{{#if schema.abstract}}{{schema.name.pascal}}{{/if}}{{lookup schema schema.name.raw}}",
    ),
  );
  expect(result.requirements.exact.map((r) => r.path)).toEqual([
    "schema.abstract",
    "schema.name.pascal",
    "schema.name.raw",
  ]);
  expect(result.requirements.subtree.map((r) => r.path)).toEqual(["schema"]);
  expect(result.diagnostics.map((d) => d.code)).toContain(
    "template.analysis.subtree",
  );
});

test("snapshot dependency closure and strict render", () => {
  const s = snapshot("{{> shared}}", [
    { source: "shared", content: "{{file.symbol}}" },
  ]);
  expect(analyze(s).dependencies.map((d) => d.source)).toEqual(["shared"]);
  expect(renderSnapshot(s, { file: { symbol: "UserDto" } })).toBe("UserDto");
  expect(() => renderSnapshot(snapshot("{{missing.value}}"), {})).toThrow();
  expect(() => analyze(snapshot("{{> shared}}"))).toThrow();
  expect(() =>
    analyze(
      snapshot("{{> shared}}", [{ source: "shared", content: "{{> shared}}" }]),
    ),
  ).toThrow();
});
test("immutable snapshot identity includes dependencies", () => {
  const a = snapshot("root", [{ source: "shared", content: "a" }]);
  const b = snapshot("root", [{ source: "shared", content: "b" }]);
  expect(identity(a)).not.toEqual(identity(b));
  expect(() =>
    parseSnapshot({ ...a, vocabulary: "old" }, "handlebars"),
  ).toThrow();
  expect(() =>
    parseSnapshot({ ...a, version: "dryv.templates/v1alpha2" }, "handlebars"),
  ).toThrow();
});
test("real HTTP analysis and rendering reject snapshot mismatch", async () => {
  const app = await createApp();
  try {
    const s = snapshot("{{file.symbol}}");
    const result = await app.inject({
      method: "POST",
      url: "/analysis",
      payload: { snapshot: s },
    });
    expect(result.statusCode).toBe(200);
    const rendered = await app.inject({
      method: "POST",
      url: "/render",
      payload: {
        request_id: "one",
        snapshot: s,
        identity: identity(s),
        context: { file: { symbol: "UserDto" } },
      },
    });
    expect(rendered.statusCode).toBe(200);
    expect(rendered.json().content).toBe("UserDto");
    const stale = await app.inject({
      method: "POST",
      url: "/render",
      payload: {
        request_id: "two",
        snapshot: s,
        identity: { digest: "stale" },
        context: {},
      },
    });
    expect(stale.statusCode).toBe(400);
  } finally {
    await app.close();
  }
});

test("the zod pack fixture requests classifications and JSON literals, never kind reconstruction", async () => {
  const template = await Bun.file(
    new URL(
      "../../../../../source/engine/python/engine/tests/fixtures/packs/zod/templates/src/{schema}/$(name).schema.ts.hbs",
      import.meta.url,
    ),
  ).text();
  const paths = analyze(snapshot(template)).requirements.exact.map(
    (r) => r.path,
  );
  expect(paths).toContain("schema.fields[].value.is.uuid");
  expect(paths).toContain(
    "schema.fields[].value.property.primitive.constraints.length.has_min",
  );
  expect(paths).toContain("schema.fields[].default.value_json");
  expect(paths).toContain(
    "schema.fields[].value.property.primitive.constraints.pattern.match_json[]",
  );
  expect(paths).toContain("schema.invariants[].message_json");
  expect(paths).toContain(
    "schema.invariants[].form.comparisons[].left.value_json",
  );
  expect(paths.filter((path) => path.endsWith(".kind"))).toEqual([]);
});

test("rich-context conformance: same leaf requirements as every analysed renderer", async () => {
  const conformance = new URL("../../_conformance/", import.meta.url);
  const template = await Bun.file(
    new URL("rich-context.hbs", conformance),
  ).text();
  const expected = (await Bun.file(
    new URL("rich-context.expected.json", conformance),
  ).json()) as string[];
  const paths = analyze(snapshot(template)).requirements.exact.map(
    (r) => r.path,
  );
  const leaves = paths.filter(
    (path) =>
      !paths.some(
        (other) =>
          other !== path &&
          (other.startsWith(`${path}.`) || other.startsWith(`${path}[`)),
      ),
  );
  expect(leaves.sort()).toEqual([...expected].sort());
});
