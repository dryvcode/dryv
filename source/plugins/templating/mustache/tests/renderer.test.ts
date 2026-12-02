import { expect, test } from "bun:test";

import { MustacheRenderer } from "#root/src/rendering/renderer.js";

const renderer = new MustacheRenderer();

test("renders explicit context with native escaping", () => {
  const result = renderer.render({
    template: "Hello {{name}} {{html}}",
    context: { name: "Ada", html: "<b>x</b>" },
    configuration: {},
  });
  expect(result).toBe("Hello Ada &lt;b&gt;x&lt;&#x2F;b&gt;");
});

test("supports explicit unescaped variables through Mustache syntax", () => {
  const result = renderer.render({
    template: "{{{html}}}",
    context: { html: "<b>x</b>" },
    configuration: {},
  });
  expect(result).toBe("<b>x</b>");
});

test("renders sections and inverted sections from JSON-only context", () => {
  const template =
    "{{#fields}}{{name}}={{type}};{{/fields}}{{^fields}}empty{{/fields}}";
  expect(
    renderer.render({
      template,
      context: {
        fields: [
          { name: "id", type: "string" },
          { name: "count", type: "number" },
        ],
      },
      configuration: {},
    }),
  ).toBe("id=string;count=number;");

  expect(
    renderer.render({ template, context: { fields: [] }, configuration: {} }),
  ).toBe("empty");
});

test("missing values render as empty text", () => {
  expect(
    renderer.render({
      template: "before{{missing}}after",
      context: {},
      configuration: {},
    }),
  ).toBe("beforeafter");
});

test("invalid Mustache syntax fails rendering", () => {
  expect(() =>
    renderer.render({
      template: "{{#items}}",
      context: { items: [] },
      configuration: {},
    }),
  ).toThrow();
});

test("unknown renderer configuration is rejected", () => {
  expect(() =>
    renderer.render({
      template: "ok",
      context: {},
      configuration: { hiddenMagic: true },
    }),
  ).toThrow(/unsupported Mustache configuration/);
});
