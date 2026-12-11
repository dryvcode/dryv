import { expect, test } from "bun:test";

import { HandlebarsRenderer } from "#root/src/rendering/renderer.js";

const renderer = new HandlebarsRenderer();

test("renders explicit context with native escaping", () => {
  const result = renderer.render({
    template: "Hello {{name}} {{html}}",
    context: { name: "Ada", html: "<b>x</b>" },
    configuration: {},
  });
  expect(result).toBe("Hello Ada &lt;b&gt;x&lt;/b&gt;");
});

test("supports explicit noEscape configuration", () => {
  const result = renderer.render({
    template: "{{html}}",
    context: { html: "<b>x</b>" },
    configuration: { noEscape: true },
  });
  expect(result).toBe("<b>x</b>");
});

test("strict mode fails on missing values", () => {
  expect(() =>
    renderer.render({
      template: "{{missing}}",
      context: {},
      configuration: { strict: true },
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
  ).toThrow(/unsupported Handlebars configuration/);
});
