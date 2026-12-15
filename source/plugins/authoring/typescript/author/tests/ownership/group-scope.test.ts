import { describe, expect, test } from "bun:test";

import { dryv, mergeRegistrations, policy } from "#root/src/index";

describe("group semantic scope", () => {
  test("authors parent, description, policies, and declared HTTP root", () => {
    const shared = dryv.group({ name: "shared" });
    const sharedPolicies = shared.policies({
      Authenticated: policy({ description: "Authenticated user" }).custom(),
    });
    const core = dryv.group({ name: "core" });
    const users = dryv
      .group({ name: "users" })
      .description("User capabilities")
      .parent(core)
      .policies(sharedPolicies.Authenticated)
      .facets({ http: { root: "/users" } });

    const state = dryv
      .app({ name: "app" })
      .groups(shared, core, users)
      .snapshot();

    expect(state.groups.users).toEqual(
      expect.objectContaining({
        kind: "group",
        parent: core.ref(),
        description: "User capabilities",
        policies: [sharedPolicies.Authenticated.ref()],
        facets: { http: { root: "/users" } },
      }),
    );
    expect(state.groups.core?.policies).toEqual([]);
  });

  test("scope facet validation matches canonical HTTP root rules", () => {
    const group = dryv.group({ name: "users" });
    expect(() => group.facets({ http: { root: "users" } })).toThrow(
      "HTTP scope root must start with '/'",
    );
    expect(() => group.facets({ http: { root: "/users/" } })).toThrow(
      "HTTP scope root must not end with '/' unless it is the root path",
    );
    expect(() => group.facets({ http: { root: "/users//active" } })).toThrow(
      "HTTP scope root must not contain empty path segments",
    );
    expect(() => group.facets({ http: { root: "/users?q=1" } })).toThrow(
      "HTTP scope root must not contain query or fragment syntax",
    );
  });
});

describe("mergeRegistrations", () => {
  test("merges maps and rejects a repeated name instead of overwriting it", () => {
    expect(
      mergeRegistrations<Record<string, number>>({ A: 1 }, { B: 2 }),
    ).toEqual({ A: 1, B: 2 });
    expect(() =>
      mergeRegistrations<Record<string, number>>({ A: 1 }, { A: 2 }),
    ).toThrow('duplicate registration name "A"');
  });
});
