import { describe, expect, test } from "bun:test";
import {
  dryv,
  field,
  policy,
  projection,
  property,
  schema,
  storage,
} from "@dryvcode/author";

import { recordsFromState } from "#/mapping/document";

function schemaRecord(
  state: ReturnType<ReturnType<typeof dryv.app>["snapshot"]>,
  name: string,
): Record<string, unknown> | undefined {
  const record = recordsFromState(state, "/authoring/schema-hardening.ts").find(
    (item) => item.kind === "schema" && item.name === name,
  );
  return record?.value as Record<string, unknown> | undefined;
}

describe("schema hardening", () => {
  test("projection purposes resolve eligible fields and policies", () => {
    const users = dryv.group({ name: "users" });
    const values = users.properties({
      Id: property.string.uuid(),
      Text: property.string(),
    });
    const policies = users.policies({
      ReadName: policy().custom(),
      WriteName: policy().custom(),
    });
    const models = users.schemas({
      User: schema({
        id: field(values.Id).system(),
        slug: field(values.Text).createOnly(),
        tenant: field(values.Text).context(),
        status: field(values.Text).transition(),
        name: field(values.Text)
          .policy({
            read: policies.ReadName,
            write: policies.WriteName,
          })
          .query({ filter: ["contains"] }),
        secret: field(values.Text).sensitive(),
        plain: field(values.Text),
      }),
    });

    users.schemas({
      UserRead: schema({}).projection(
        projection(models.User).read().policies(policies.ReadName),
      ),
      UserCreate: schema({}).projection(
        projection(models.User).create().policies(policies.WriteName),
      ),
      UserEdit: schema({}).projection(
        projection(models.User).edit().policies(policies.WriteName),
      ),
      UserQuery: schema({}).projection(
        projection(models.User).query().policies(policies.ReadName),
      ),
    });

    const state = dryv.app({ name: "projection" }).groups(users).snapshot();

    expect(schemaRecord(state, "users.UserRead")?.projection).toEqual({
      source: { $ref: "#/schemas/users.User" },
      purpose: "read",
      policies: [{ $ref: "#/policies/users.ReadName" }],
      fields: {
        id: { from: "id" },
        name: { from: "name" },
        plain: { from: "plain" },
        slug: { from: "slug" },
        status: { from: "status" },
        tenant: { from: "tenant" },
      },
    });
    expect(schemaRecord(state, "users.UserCreate")?.projection).toEqual({
      source: { $ref: "#/schemas/users.User" },
      purpose: "create",
      policies: [{ $ref: "#/policies/users.WriteName" }],
      fields: {
        name: { from: "name" },
        plain: { from: "plain" },
        slug: { from: "slug" },
      },
    });
    expect(schemaRecord(state, "users.UserEdit")?.projection).toEqual({
      source: { $ref: "#/schemas/users.User" },
      purpose: "edit",
      policies: [{ $ref: "#/policies/users.WriteName" }],
      fields: {
        name: { from: "name" },
        plain: { from: "plain" },
      },
    });
    expect(schemaRecord(state, "users.UserQuery")?.projection).toEqual({
      source: { $ref: "#/schemas/users.User" },
      purpose: "query",
      policies: [{ $ref: "#/policies/users.ReadName" }],
      fields: {
        name: { from: "name" },
      },
    });
  });

  test("projection requires an explicit purpose", () => {
    const users = dryv.group({ name: "users" });
    const values = users.properties({ Text: property.string() });
    const models = users.schemas({
      User: schema({ name: field(values.Text) }),
    });
    users.schemas({
      UserShape: schema({}).projection(projection(models.User)),
    });

    expect(() =>
      dryv.app({ name: "missing-purpose" }).groups(users).snapshot(),
    ).toThrow("projection purpose must be selected explicitly");
  });

  test("custom projection requires an explicit pick", () => {
    const users = dryv.group({ name: "users" });
    const values = users.properties({ Text: property.string() });
    const models = users.schemas({
      User: schema({ name: field(values.Text) }),
    });
    users.schemas({
      UserShape: schema({}).projection(projection(models.User).custom()),
    });

    const state = dryv
      .app({ name: "custom-selection" })
      .groups(users)
      .snapshot();
    expect(() => recordsFromState(state, "/bad.ts")).toThrow(
      "custom projection requires an explicit non-empty pick selection",
    );
  });

  test("projection rejects protected fields without required policies", () => {
    const users = dryv.group({ name: "users" });
    const values = users.properties({ Text: property.string() });
    const policies = users.policies({ ReadName: policy().custom() });
    const models = users.schemas({
      User: schema({
        name: field(values.Text).policy({ read: policies.ReadName }),
      }),
    });
    users.schemas({
      UserRead: schema({}).projection(
        projection(models.User).read().pick("name"),
      ),
    });

    const state = dryv.app({ name: "missing-policy" }).groups(users).snapshot();
    expect(() => recordsFromState(state, "/bad.ts")).toThrow(
      "purpose read cannot select source field users.User.name",
    );
  });

  test("projection rejects abstract sources", () => {
    const users = dryv.group({ name: "users" });
    const values = users.properties({ Text: property.string() });
    const models = users.schemas({
      Entity: schema({ name: field(values.Text) }).abstract(),
    });
    users.schemas({
      EntityRead: schema({}).projection(projection(models.Entity).read()),
    });

    const state = dryv
      .app({ name: "abstract-source" })
      .groups(users)
      .snapshot();
    expect(() => recordsFromState(state, "/bad.ts")).toThrow(
      "projection source users.Entity cannot be abstract",
    );
  });

  test("storage inheritance permits abstract rules completed by a concrete name", () => {
    const records = dryv.group({ name: "records" });
    const values = records.properties({
      Id: property.string.uuid(),
      Timestamp: property.temporal.instant().precision("millisecond"),
      Text: property.string(),
    });
    const base = records.schemas({
      StoredRecord: schema({
        id: field(values.Id),
        createdAt: field(values.Timestamp),
      })
        .abstract()
        .facets({
          storage: storage()
            .primaryKey("id")
            .indexes({ fields: ["createdAt"], name: "created" }),
        }),
    });
    records.schemas({
      Customer: schema({ name: field(values.Text) })
        .extends(base.StoredRecord)
        .facets({
          storage: storage("customers").indexes({ fields: ["name"] }),
        }),
    });

    const state = dryv.app({ name: "storage" }).groups(records).snapshot();
    expect(() => recordsFromState(state, "/storage.ts")).not.toThrow();
  });

  test("storage inheritance requires concrete descendants to complete storage identity", () => {
    const records = dryv.group({ name: "records" });
    const values = records.properties({ Id: property.string.uuid() });
    const base = records.schemas({
      StoredRecord: schema({ id: field(values.Id) })
        .abstract()
        .facets({ storage: storage().primaryKey("id") }),
    });
    records.schemas({
      Customer: schema({}).extends(base.StoredRecord),
    });

    const state = dryv.app({ name: "storage-name" }).groups(records).snapshot();
    expect(() => recordsFromState(state, "/bad.ts")).toThrow(
      "inherits storage rules and must declare its own storage name",
    );
  });

  test("storage inheritance rejects primary-key and index redefinition", () => {
    const records = dryv.group({ name: "records" });
    const values = records.properties({
      Id: property.string.uuid(),
      Text: property.string(),
    });
    const base = records.schemas({
      StoredRecord: schema({
        id: field(values.Id),
        code: field(values.Text),
      })
        .abstract()
        .facets({
          storage: storage()
            .primaryKey("id")
            .indexes({ fields: ["code"], name: "by-code" }),
        }),
    });
    records.schemas({
      PrimaryKeyConflict: schema({})
        .extends(base.StoredRecord)
        .facets({ storage: storage("pk-conflict").primaryKey("id") }),
      IndexConflict: schema({})
        .extends(base.StoredRecord)
        .facets({
          storage: storage("index-conflict").indexes({
            fields: ["code"],
            name: "by-code",
          }),
        }),
    });

    const state = dryv
      .app({ name: "storage-conflicts" })
      .groups(records)
      .snapshot();
    expect(() => recordsFromState(state, "/bad.ts")).toThrow(
      /cannot redefine inherited storage primary key|conflicts with an inherited index/,
    );
  });

  test("concrete stored schemas are inheritance terminals", () => {
    const records = dryv.group({ name: "records" });
    const values = records.properties({ Id: property.string.uuid() });
    const models = records.schemas({
      Customer: schema({ id: field(values.Id) }).facets({
        storage: storage("customers").primaryKey("id"),
      }),
    });
    records.schemas({
      PremiumCustomer: schema({}).extends(models.Customer),
    });

    const state = dryv
      .app({ name: "terminal-storage" })
      .groups(records)
      .snapshot();
    expect(() => recordsFromState(state, "/bad.ts")).toThrow(
      "cannot extend concrete stored schema records.Customer",
    );
  });
});
