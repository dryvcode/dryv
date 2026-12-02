import { expect, test } from "bun:test";

import { LiquidRenderer } from "#root/src/rendering/renderer.js";

const renderer = new LiquidRenderer();

test("renders explicit JSON context with native Liquid filters", () => {
  const result = renderer.render({
    template: "Hello {{ name | upcase }}!",
    context: { name: "Ada" },
    configuration: {},
  });
  expect(result).toBe("Hello ADA!");
});

test("renders loops and conditionals from JSON-only context", () => {
  const template =
    "{% if fields.size > 0 %}{% for field in fields %}{{ field.name }}={{ field.type }};{% endfor %}{% else %}empty{% endif %}";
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

test("missing values fail by default", () => {
  expect(() =>
    renderer.render({
      template: "before{{ missing }}after",
      context: {},
      configuration: {},
    }),
  ).toThrow();
});

test("strictVariables makes missing context explicit", () => {
  expect(() =>
    renderer.render({
      template: "{{ missing }}",
      context: {},
      configuration: { strictVariables: true },
    }),
  ).toThrow();
});

test("outputEscape can be enabled explicitly", () => {
  expect(
    renderer.render({
      template: "{{ html }}",
      context: { html: "<b>x</b>" },
      configuration: { outputEscape: "escape" },
    }),
  ).toBe("&lt;b&gt;x&lt;/b&gt;");
});

test("invalid Liquid syntax fails rendering", () => {
  expect(() =>
    renderer.render({
      template: "{% if enabled %}",
      context: { enabled: true },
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
  ).toThrow(/unsupported Liquid configuration/);
});

test("invalid renderer configuration values are rejected", () => {
  expect(() =>
    renderer.render({
      template: "ok",
      context: {},
      configuration: { outputEscape: "html" },
    }),
  ).toThrow(/outputEscape must be one of/);
});

test("ambient date filters are disabled for deterministic rendering", () => {
  expect(() =>
    renderer.render({
      template: "{{ 'now' | date: '%Y' }}",
      context: {},
      configuration: {},
    }),
  ).toThrow(/disabled because Dryv rendering cannot depend on ambient time/);
});

test("partial and layout lookups cannot access the filesystem", () => {
  expect(() =>
    renderer.render({
      template: "{% render 'outside-template' %}",
      context: {},
      configuration: {},
    }),
  ).toThrow();
});
