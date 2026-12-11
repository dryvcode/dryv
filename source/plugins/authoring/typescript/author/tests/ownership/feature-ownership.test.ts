import { describe, expect, test } from "bun:test";

import * as author from "#root/src/index";

describe("feature-owned declarations", () => {
  test("named operations and callback facets preserve the existing author state", () => {
    const users = author.dryv.group({ name: "users" });
    const accounts = users.feature("Accounts");
    const user = users.schema("User", {});
    const create = author.operation().input(user.asRef()).output(user.asRef());
    const bindHttp = (input: typeof create.in, output: typeof create.out) =>
      author.http("POST", "/users").input(input, author.body()).output(output);

    const existing = create
      .facets({ http: bindHttp(create.in, create.out) })
      .toState();
    const provided = accounts.operation(
      "CreateUser",
      create.facets(({ input, output }) => ({ http: bindHttp(input, output) })),
    );
    const state = author.dryv
      .app({ name: "ownership" })
      .groups(users)
      .provides(provided)
      .snapshot();

    expect(state.operations.users?.CreateUser).toEqual({
      ...existing,
      group: users.ref(),
      feature: accounts.ref(),
    });
    expect(() => author.schema({}).asRef()).toThrow("registered");
  });

  test("declarations registered through a feature name it and its group", () => {
    const users = author.dryv.group({ name: "users" });
    const accounts = users.feature("Accounts").description("User accounts");
    const ids = accounts.properties({ Id: author.property.string.uuid() });
    const owned = accounts.schemas({
      User: author.schema({ id: author.field(ids.Id) }),
    });
    const shared = users.schemas({
      AuditEntry: author.schema({ id: author.field(ids.Id) }),
    });
    const operations = accounts.operations({
      GetUser: author.operation().output(owned.User),
    });

    const state = author.dryv
      .app({ name: "ownership" })
      .groups(users)
      .snapshot();

    const feature = state.features.users?.Accounts;
    expect(feature).toEqual(
      expect.objectContaining({
        group: users.ref(),
        description: "User accounts",
      }),
    );
    expect(feature).not.toHaveProperty("schemas");
    expect(feature).not.toHaveProperty("parent");
    expect(state.groups.users).not.toHaveProperty("features");

    const accountsRef =
      feature === undefined
        ? undefined
        : expect.objectContaining({
            kind: "feature",
            identity: feature.identity,
          });
    expect(state.schemas.users?.User?.group).toEqual(users.ref());
    expect(state.schemas.users?.User?.feature).toEqual(accountsRef);
    expect(state.primitives.users?.Id?.feature).toEqual(accountsRef);
    expect(state.operations.users?.GetUser?.feature).toEqual(accountsRef);

    expect(state.schemas.users?.AuditEntry?.group).toEqual(users.ref());
    expect(state.schemas.users?.AuditEntry).not.toHaveProperty("feature");
    expect(shared.AuditEntry.kind).toBe("schema");
    expect(operations.GetUser.kind).toBe("operation");
  });

  test("expressions are owned declarations with metadata", () => {
    const pricing = author.dryv.group({ name: "pricing" });
    const quotes = pricing.feature("Quotes");
    quotes.expressions({
      IsExpensive: author
        .value(true)
        .description("Quote is expensive")
        .tags("pricing"),
    });

    const state = author.dryv
      .app({ name: "pricing" })
      .groups(pricing)
      .snapshot();
    const expression = state.expressions.pricing?.IsExpensive;

    expect(expression?.group).toEqual(pricing.ref());
    expect(expression?.feature?.kind).toBe("feature");
    expect(expression?.description).toBe("Quote is expensive");
    expect(expression?.tags).toEqual(["pricing"]);
    expect(expression?.value).toEqual({ value: true });
  });

  test("an unregistered feature cannot own declarations", () => {
    expect(() => author.feature().schemas({ User: author.schema({}) })).toThrow(
      "Feature must be registered on a Group",
    );
  });

  test("a declaration cannot belong to two features", () => {
    const users = author.dryv.group({ name: "users" });
    const accounts = users.feature("Accounts");
    const billing = users.feature("Billing");
    const user = author.schema({});
    accounts.schemas({ User: user });

    expect(() => billing.schemas({ Other: user })).toThrow();
  });

  test("feature and group registration names share one group namespace", () => {
    const users = author.dryv.group({ name: "users" });
    users.feature("Accounts").schemas({ User: author.schema({}) });

    expect(() => users.schemas({ User: author.schema({}) })).toThrow(
      "duplicate users.schemas registration name: User",
    );
  });
});

test("failure profiles expose only reachable failures and respect local overrides", () => {
  const group = author.dryv.group({ name: "folders" });
  const { Missing, Conflict, Specific } = group.failures({
    Missing: author.failure("missing"),
    Conflict: author.failure("conflict"),
    Specific: author.failure("specific"),
  });
  const { Folder } = group.schemas({ Folder: author.schema({}) });
  const shared = author
    .failureProfile()
    .http(
      author.mapFailure(Missing, 404),
      author.mapFailure(Conflict, 409),
      author.mapFailure(Specific, 409),
    );
  const writes = author
    .failureProfile()
    .database(author.databaseFailure("unique", Conflict));
  const feature = group.feature("Folders").failureDefaults(shared, { writes });
  const read = author
    .operation()
    .facets({ http: author.http("GET", "/folders") });
  feature.operation("List", read);
  expect(read.toState().facets.http?.failures).toEqual([]);
  const create = author
    .operation()
    .mutation(author.mutation.create(Folder))
    .useFailures(
      author.failureProfile().database(
        author.databaseFailure("unique", Specific, {
          constraint: "folder_code",
        }),
      ),
    )
    .facets({ http: author.http("POST", "/folders").failure(Conflict, 422) });
  feature.operation("Create", create);
  expect(
    create.toState().databaseFailures?.map((mapping) => mapping.constraint),
  ).toEqual(["folder_code", undefined]);
  expect(
    create.toState().facets.http?.failures.map((mapping) => mapping.status),
  ).toEqual([422, 409]);
  feature.failureDefaults(
    author.failureProfile().http(author.mapFailure(Specific, 400)),
  );
  expect(() => create.toState()).toThrow("Conflicting failure defaults");
});

describe("feature registration", () => {
  test("a feature name is registered once per group, with a message that names both", () => {
    const users = author.dryv.group({ name: "users" });
    users.feature("Accounts");
    expect(() => users.feature("Accounts")).toThrow(
      "duplicate users.features registration name: Accounts",
    );
    // The same feature name in another group is a different feature.
    expect(() =>
      author.dryv.group({ name: "billing" }).feature("Accounts"),
    ).not.toThrow();
  });
});
