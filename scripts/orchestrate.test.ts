import { describe, expect, test } from "bun:test";
import {
  childColorEnvironment,
  configuredEnginePort,
  hasExpectedRenderers,
} from "./dev.ts";
import {
  aggregateFailures,
  docsValidationSteps,
  hasAllRendererConnections,
  runBounded,
  selectedExampleProjects,
  selectedSourceBunProjects,
  selectedSourcePythonProjects,
} from "./orchestrate.ts";

describe("repository command inventory", () => {
  test("selects maintained source packages and examples", () => {
    expect(selectedSourceBunProjects()).toHaveLength(5);
    expect(selectedSourcePythonProjects()).toHaveLength(5);
    expect(selectedExampleProjects()).toHaveLength(0);
  });

  test("summarizes every independent failure", () => {
    expect(
      aggregateFailures([
        { name: "format", code: 0 },
        { name: "unit tests", code: 1 },
        { name: "typecheck", code: 2 },
      ]),
    ).toEqual(["unit tests", "typecheck"]);
  });

  test("requires the full renderer set before generation checks", () => {
    expect(
      hasAllRendererConnections({
        template_servers: ["jinja", "handlebars", "mustache", "liquid"].map(
          (name) => ({ name }),
        ),
      }),
    ).toBe(true);
    expect(
      hasAllRendererConnections({ template_servers: [{ name: "jinja" }] }),
    ).toBe(false);
  });

  test("bounds concurrent tasks", async () => {
    let active = 0;
    let maximum = 0;
    await runBounded([1, 2, 3, 4, 5], 2, async () => {
      active++;
      maximum = Math.max(maximum, active);
      await Bun.sleep(5);
      active--;
    });
    expect(maximum).toBe(2);
  });
});

describe("dev API readiness", () => {
  test("uses the default and configured local Engine ports", () => {
    expect(configuredEnginePort({})).toBe(8750);
    expect(configuredEnginePort({ DRYV_ENGINE_PORT: "8751" })).toBe(8751);
    expect(() => configuredEnginePort({ DRYV_ENGINE_PORT: "0" })).toThrow(
      "DRYV_ENGINE_PORT must be an integer from 1 to 65535",
    );
  });

  test("preserves explicit color preferences for piped services", () => {
    expect(
      childColorEnvironment({ FORCE_COLOR: "1", NO_COLOR: "1" }),
    ).toMatchObject({
      FORCE_COLOR: "1",
      NO_COLOR: undefined,
    });
    expect(childColorEnvironment({ NO_COLOR: "1" })).toMatchObject({
      NO_COLOR: "1",
      FORCE_COLOR: undefined,
    });
  });

  test("waits for every API-owned renderer", () => {
    expect(
      hasExpectedRenderers({
        template_servers: ["jinja", "handlebars", "mustache", "liquid"].map(
          (name) => ({ name }),
        ),
      }),
    ).toBe(true);
    expect(
      hasExpectedRenderers({ template_servers: [{ name: "jinja" }] }),
    ).toBe(false);
    expect(hasExpectedRenderers(null)).toBe(false);
  });
});
