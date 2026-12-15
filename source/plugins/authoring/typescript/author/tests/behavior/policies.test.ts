import { describe, expect, test } from "bun:test";

import {
  context,
  dryv,
  either,
  expression,
  field,
  operation,
  policy,
  property,
  schema,
} from "#root/src/index";

describe("policy authoring", () => {
  test("chained requirements preserve each policy and either group", () => {
    const teams = dryv.group({ name: "teams" });
    const { Fresh, Admin, Owner, Active } = teams.policies({
      Fresh: policy().custom(),
      Admin: policy().custom(),
      Owner: policy().custom(),
      Active: policy().custom(),
    });
    const state = operation()
      .requires(Fresh)
      .requires(either(Admin, Owner), Active)
      .requires()
      .toState();
    expect(state.access.policies).toEqual([
      Fresh.ref(),
      { either: [Admin.ref(), Owner.ref()] },
      Active.ref(),
    ]);
  });

  test("supports semantic shells without rules", () => {
    const users = dryv.group({ name: "users" });
    users.policies({
      Authenticated: policy({
        description: "Establishes an authenticated user",
      }).custom(),
    });

    const state = dryv.app({ name: "app" }).groups(users).snapshot();
    expect(state.policies.users?.Authenticated).toEqual(
      expect.objectContaining({
        kind: "policy",
        description: "Establishes an authenticated user",
      }),
    );
    expect(state.policies.users?.Authenticated?.rule).toBeUndefined();
    expect(state.policies.users?.Authenticated?.context).toBeUndefined();
  });

  test("supports requires-only and provides-only contexts", () => {
    const shared = dryv.group({ name: "shared" });
    const properties = shared.properties({ Id: property.string.uuid() });

    const users = dryv.group({ name: "users" });
    const schemas = users.schemas({
      User: schema({ id: field(properties.Id) }),
    });
    users.policies({
      RequiresUser: policy().custom().requires({ user: schemas.User }),
      ProvidesId: policy().custom().provides({ id: properties.Id }),
    });

    const state = dryv.app({ name: "app" }).groups(shared, users).snapshot();
    expect(state.policies.users?.RequiresUser?.context).toEqual({
      requires: { user: schemas.User.ref() },
    });
    expect(state.policies.users?.ProvidesId?.context).toEqual({
      provides: { id: properties.Id.ref() },
    });
  });

  test("requires and provides registered property/schema refs", () => {
    const shared = dryv.group({ name: "shared" });
    const properties = shared.properties({ Id: property.string.uuid() });

    const users = dryv.group({ name: "users" });
    const schemas = users.schemas({
      User: schema({ id: field(properties.Id) }),
    });
    const expressions = users.expressions({
      IsCurrentUser: expression.equal(
        context("user", "id"),
        context("user", "id"),
      ),
    });
    users.policies({
      Member: policy({ description: "Requires membership" })
        .requires({ user: schemas.User, tenantId: properties.Id })
        .provides({ membership: schemas.User })
        .rule(expressions.IsCurrentUser),
    });

    const state = dryv.app({ name: "app" }).groups(shared, users).snapshot();
    expect(state.policies.users?.Member).toEqual(
      expect.objectContaining({
        description: "Requires membership",
        context: {
          requires: {
            tenantId: properties.Id.ref(),
            user: schemas.User.ref(),
          },
          provides: {
            membership: schemas.User.ref(),
          },
        },
        rule: expressions.IsCurrentUser.ref(),
      }),
    );
  });

  test("rejects empty context names", () => {
    const shared = dryv.group({ name: "shared" });
    const properties = shared.properties({ Id: property.string.uuid() });
    expect(() => policy().requires({ "": properties.Id })).toThrow(
      "policy context name must not be empty",
    );
  });
});
