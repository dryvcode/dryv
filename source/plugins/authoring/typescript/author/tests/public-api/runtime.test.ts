import { describe, expect, test } from "bun:test";

import {
  dryv,
  dynamic,
  expression,
  field,
  operation,
  policy,
  projection,
  property,
  relation,
  schema,
  source,
  storage,
  unknown,
  value,
} from "#root/src/index";

describe("TypeScript Author hardened authoring", () => {
  test("schema declarations provide relation field handles before registration", () => {
    const users = dryv.group({ name: "users" });
    const values = users.properties({ Id: property.string.uuid() });
    const User = schema({ id: field(values.Id) });
    const Session = schema({
      userId: field(values.Id).relation({
        target: User.field("id"),
        cardinality: relation.manyToOne(),
      }),
    });

    const schemas = users.schemas({ User, Session });
    const state = dryv
      .app({ name: "declaration-field-reference" })
      .groups(users)
      .snapshot();

    expect(
      state.schemas.users?.Session?.fields.userId?.relation?.target,
    ).toEqual(schemas.User.field("id").toState());
  });

  test("operation scope stores explicit Schema-field and Policy-key refs", () => {
    const users = dryv.group({ name: "users" });
    const ids = users.properties({ Id: property.string.uuid() });
    const models = users.schemas({ User: schema({ id: field(ids.Id) }) });
    const policies = users.policies({
      CurrentUser: policy().custom().provides({ id: ids.Id }),
    });
    const state = operation()
      .requires(policies.CurrentUser)
      .scope({
        target: models.User.field("id"),
        source: { policy: policies.CurrentUser, name: "id" },
      })
      .toState();

    expect(state.scope?.bindings[0]).toEqual({
      target: { schema: models.User.ref(), field: "id" },
      source: { policy: policies.CurrentUser.ref(), name: "id" },
    });
    expect(() => operation().scope()).toThrow("at least one binding");
    expect(() =>
      operation().scope({
        target: models.User.field("id"),
        source: { policy: policies.CurrentUser, name: " " },
      }),
    ).toThrow("scope value name");
  });

  test("groups retain full declarations and return lightweight refs", () => {
    const shared = dryv.group({ name: "shared" });
    const Id = property.string.uuid().description("identifier");
    const properties = shared.properties({ Id });

    expect(properties.Id.kind).toBe("primitive");
    expect(properties.Id.identity).toBe(Id.identity);
    expect(properties.Id.ref()).toEqual({
      kind: Id.kind,
      identity: Id.identity,
    });
    // The declaration's own ref also carries the diagnostic `group.Name` label.
    expect(Id.ref()).toEqual({ ...properties.Id.ref(), label: "shared.Id" });
    expect("description" in properties.Id).toBe(false);
    expect("toState" in properties.Id).toBe(false);

    Id.description("updated before snapshot");
    const state = dryv.app({ name: "example" }).groups(shared).snapshot();
    expect(state.primitives.shared?.Id?.description).toBe(
      "updated before snapshot",
    );
  });

  test("author state preserves group scope and local-name reuse", () => {
    const users = dryv.group({ name: "users" });
    const payments = dryv.group({ name: "payments" });

    users.properties({
      Status: property.enum({ active: "active", disabled: "disabled" }),
    });
    payments.properties({
      Status: property.enum({ pending: "pending", paid: "paid" }),
    });

    const state = dryv
      .app({ name: "scopes" })
      .groups(users, payments)
      .snapshot();

    expect(state.enums.users?.Status).toBeDefined();
    expect(state.enums.payments?.Status).toBeDefined();
    expect(Object.keys(state.enums).sort()).toEqual(["payments", "users"]);
  });

  test("dot remains reserved for compiler qualification", () => {
    expect(dryv.group({ name: "users.admin" }).groupName()).toBe("users.admin");
    expect(() => dryv.app({ name: "my.app" })).toThrow(
      "app name must not contain '.'",
    );

    const users = dryv.group({ name: "users" });
    expect(() =>
      users.properties({ "admin.Id": property.string.uuid() }),
    ).toThrow("registration name must not contain '.'");
  });

  test("composite fields use the flat field shape", () => {
    const shared = dryv.group({ name: "shared" });
    const values = shared.properties({ Count: property.number.integer() });
    shared.properties({
      Coordinates: property.composite({
        x: field(values.Count)
          .optional()
          .nullable()
          .array({ min: 1, max: 2 })
          .tags("coordinate")
          .explain("usage", "Optional coordinate values"),
        opaque: field(unknown()),
      }),
    });

    const state = dryv.app({ name: "composite" }).groups(shared).snapshot();
    expect(state.composites.shared?.Coordinates?.fields.x).toEqual({
      target: values.Count.ref(),
      optional: true,
      nullable: true,
      array: { min: 1, max: 2 },
      tags: ["coordinate"],
      explanations: [{ kind: "usage", text: "Optional coordinate values" }],
    });
    expect(state.composites.shared?.Coordinates?.fields.opaque).toEqual({
      target: { kind: "unknown" },
    });
  });

  test("schema fields use semantic mutation, relations, query, and metadata", () => {
    const shared = dryv.group({ name: "shared" });
    const values = shared.properties({
      Id: property.string.uuid(),
      Name: property.string(),
    });
    const entities = shared.schemas({
      Entity: schema({ id: field(values.Id) }).abstract(),
    });
    shared.schemas({
      User: schema({
        id: field(values.Id).system().tags("identifier"),
        name: field(values.Name)
          .optional()
          .nullable()
          .query({ filter: "*", sort: true, search: true }),
        ownerId: field(values.Id).relation({
          target: () => entities.Entity.field("id"),
          cardinality: relation.manyToOne(),
          onDelete: relation.restrict(),
        }),
      }),
    });

    const state = dryv.app({ name: "fields" }).groups(shared).snapshot();
    expect(state.schemas.shared?.User?.fields.id).toEqual({
      target: values.Id.ref(),
      mutation: "system",
      tags: ["identifier"],
    });
    expect(state.schemas.shared?.User?.fields.name?.query).toEqual({
      filter: "*",
      sort: true,
      search: true,
    });
    expect(state.schemas.shared?.User?.fields.ownerId?.relation).toEqual({
      target: entities.Entity.field("id").toState(),
      cardinality: "many-to-one",
      onDelete: "restrict",
    });
  });

  test("sources are subordinate to fields and bind named operation inputs", () => {
    const shared = dryv.group({ name: "shared" });
    const values = shared.properties({ Status: property.string() });
    const operations = shared.operations({
      StatusOptions: operation()
        .input({ status: values.Status })
        .output(values.Status),
    });
    shared.schemas({
      Filter: schema({
        status: field(values.Status).sources({
          choices: source.options(operations.StatusOptions).output(),
          resolver: source
            .resolve(operations.StatusOptions)
            .output()
            .input("status", source.value()),
        }),
      }),
    });

    const state = dryv.app({ name: "sources" }).groups(shared).snapshot();
    expect(state.schemas.shared?.Filter?.fields.status?.sources).toEqual({
      choices: {
        purpose: "options",
        output: operations.StatusOptions.out.toState(),
      },
      resolver: {
        purpose: "resolve",
        output: operations.StatusOptions.out.toState(),
        inputs: [
          {
            target: operations.StatusOptions.in.status.toState(),
            source: { kind: "value" },
          },
        ],
      },
    });
    expect("sources" in state).toBe(false);
  });

  test("storage is a schema facet and projection selectors remain author-only", () => {
    const shared = dryv.group({ name: "shared" });
    const values = shared.properties({
      Id: property.string.uuid(),
      Name: property.string(),
    });
    const users = shared.schemas({
      User: schema({
        id: field(values.Id),
        name: field(values.Name),
      }).facets({
        storage: storage("users")
          .primaryKey("id")
          .indexes({ fields: ["name"], unique: true }),
      }),
    });
    shared.schemas({
      UserRead: schema({}).projection(
        projection(users.User)
          .purpose("read")
          .pick("id", "name")
          .rename({ name: "displayName" })
          .usage({ displayName: { optional: true } }),
      ),
    });

    const state = dryv
      .app({ name: "schema-semantics" })
      .groups(shared)
      .snapshot();
    expect(state.schemas.shared?.User?.facets?.storage).toEqual({
      name: "users",
      kind: "persistent",
      primaryKey: ["id"],
      indexes: [{ fields: ["name"], unique: true }],
    });
    expect(state.schemas.shared?.UserRead?.projection).toEqual({
      source: users.User.ref(),
      purpose: "read",
      selection: {
        pick: ["id", "name"],
        rename: { name: "displayName" },
        usage: { name: { optional: true } },
      },
    });
    expect("storage" in state).toBe(false);
  });

  test("semantic metadata is available only on supported hardened surfaces", () => {
    const shared = dryv
      .group({ name: "shared" })
      .tags("scope")
      .explain("info", "Shared scope");
    const values = shared.properties({ Id: property.string.uuid() });
    const policies = shared.policies({
      CanRead: policy()
        .custom()
        .tags("authorization")
        .explain("security", "Read guard"),
    });
    shared.schemas({
      User: schema({ id: field(values.Id) })
        .tags("entity")
        .explain("info", "User meaning"),
    });

    const state = dryv
      .app({ name: "metadata" })
      .tags("application")
      .explain("info", "Root app")
      .groups(shared)
      .policies(policies.CanRead)
      .snapshot();

    expect(state.groups.shared?.tags).toEqual(["scope"]);
    expect(state.policies.shared?.CanRead?.explanations).toEqual([
      { kind: "security", text: "Read guard" },
    ]);
    expect(state.schemas.shared?.User?.tags).toEqual(["entity"]);
    expect(state.rootApplications.metadata?.tags).toEqual(["application"]);
  });

  test("intrinsics stay inline and generics remain registered", () => {
    const shared = dryv.group({ name: "shared" });
    const values = shared.properties({ Count: property.number.integer() });
    const users = shared.schemas({
      User: schema({
        count: field(values.Count),
        opaque: field(unknown()),
        runtime: field(dynamic()).optional(),
      }),
    });
    const generic = shared.properties({
      Box: property.generic.define((T) =>
        property.composite({ value: field(T) }),
      ),
    });
    shared.properties({
      UserBox: property.generic.apply(generic.Box, [users.User]),
    });

    const state = dryv.app({ name: "types" }).groups(shared).snapshot();
    expect(state.schemas.shared?.User?.fields.opaque?.target).toEqual({
      kind: "unknown",
    });
    expect(state.schemas.shared?.User?.fields.runtime?.target).toEqual({
      kind: "dynamic",
    });
    expect(state.generics.shared?.Box?.genericKind).toBe("definition");
    expect(state.generics.shared?.UserBox?.genericKind).toBe("application");
  });

  test("registered expressions remain valid schema defaults", () => {
    const shared = dryv.group({ name: "shared" });
    const values = shared.properties({ Name: property.string() });
    const expressions = shared.expressions({
      DefaultName: value("unknown"),
      IsKnown: expression.notEqual(value("unknown"), value("known")),
    });
    shared.schemas({
      User: schema({
        name: field(values.Name).default(expressions.DefaultName),
      }),
    });

    const state = dryv.app({ name: "defaults" }).groups(shared).snapshot();
    expect(state.schemas.shared?.User?.fields.name?.default).toEqual(
      expressions.DefaultName.ref(),
    );
  });
});

test("enum lists and explicit maps produce the same member state", () => {
  expect(property.enum(["disabled", "active"]).toState().values).toEqual(
    property.enum({ active: "active", disabled: "disabled" }).toState().values,
  );
  expect(property.enum({ InProgress: "in-progress" }).toState().values).toEqual(
    { InProgress: { value: "in-progress" } },
  );
});

test("enum authoring rejects invalid identifiers and duplicate list items", () => {
  for (const invalid of [
    "1st",
    "1-in-progress",
    "-pending",
    ".pending",
    "$pending",
  ]) {
    expect(() => property.enum([invalid])).toThrow("invalid enum member key");
  }
  expect(() => property.enum({ "1st": 1 })).toThrow("invalid enum member key");
  expect(() => property.enum(["active", "active"])).toThrow(
    "duplicate enum member",
  );
});

test("enum lists derive identifier keys from kebab-case values", () => {
  expect(
    property.enum(["in-progress", "waiting-for-review"]).toState().values,
  ).toEqual({
    in_progress: { value: "in-progress" },
    waiting_for_review: { value: "waiting-for-review" },
  });
  expect(() => property.enum(["in-progress", "in_progress"])).toThrow(
    "duplicate enum member",
  );
});
