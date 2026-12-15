import { describe, expect, test } from "bun:test";

import * as author from "#root/src/index";

describe("TypeScript Author app root", () => {
  test("retains single-app entrypoints alongside project composition", () => {
    const app = author.dryv.app({ name: "example" });

    expect(author.isDryvApp(app)).toBe(true);
    expect(app[author.DRYV_APP_BRAND]).toBe(true);
    expect("DryvProject" in author).toBe(false);
    expect("DRYV_PROJECT_BRAND" in author).toBe(true);
    expect("isDryvProject" in author).toBe(false);
  });

  test("authors the canonical application semantic scope", () => {
    const shared = author.dryv.group({ name: "shared" });
    const policies = shared.policies({ Available: author.policy().custom() });

    const ui = author.dryv.group({ name: "ui" });
    const features = ui.features({ Core: author.feature() });
    const surfaces = ui.surfaces({ Web: author.surface.web() });
    ui.views({ Main: author.view().presentation("web", surfaces.Web) });

    const state = author.dryv
      .app({ name: "example", description: "Example application" })
      .groups(shared, ui)
      .policies(policies.Available)
      .facets({ http: { root: "/api" } })
      .surfaces(surfaces.Web)
      .snapshot();

    expect(state.features.ui?.Core?.group).toEqual(ui.ref());
    expect(state.views.ui?.Main?.presentations).toEqual({
      web: { surface: surfaces.Web.ref() },
    });
    expect(state.rootApplications.example).toEqual(
      expect.objectContaining({
        kind: "application",
        description: "Example application",
        groups: [shared.ref(), ui.ref()],
        policies: [policies.Available.ref()],
        facets: { http: { root: "/api" } },
        surfaces: [surfaces.Web.ref()],
      }),
    );
    const application = state.rootApplications.example;
    if (application === undefined)
      throw new Error("expected example application");
    expect("features" in application).toBe(false);
    expect("presentations" in application).toBe(false);
    expect("presentations" in state).toBe(false);
    expect(features.Core.kind).toBe("feature");
  });
});
