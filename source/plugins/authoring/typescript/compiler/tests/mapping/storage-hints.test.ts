import { describe, expect, test } from "bun:test";

import {
  dryv,
  field,
  geometry,
  operation,
  property,
  type StorageFacet,
  schema,
  storage,
} from "@dryvcode/author";

import { recordsFromState } from "#/index";

interface CompiledStorageSchema {
  facets: {
    storage: { indexes: readonly unknown[]; constraints: readonly unknown[] };
  };
}
interface CompiledGeometrySchema {
  fields: {
    area: { geometry: { shape: string; srid: number; geography: boolean } };
  };
}

describe("storage hints", () => {
  test("access methods distinguish otherwise identical index keys", () => {
    const geo = dryv.group({ name: "geo" });
    const props = geo.properties({ Name: property.string() });
    geo.schemas({
      Feature: schema({ name: field(props.Name) }).facets({
        storage: storage("features").index("name").using("gist").index("name"),
      }),
    });
    const record = recordsFromState(
      dryv.app({ name: "geo" }).groups(geo).snapshot(),
      "/authoring/geo.ts",
    ).find((item) => item.kind === "schema" && item.name === "geo.Feature");
    expect(record?.value).toMatchObject({
      facets: {
        storage: {
          indexes: [{ fields: ["name"], method: "gist" }, { fields: ["name"] }],
        },
      },
    });
  });

  test("rename hints lower to the IR names", () => {
    const blog = dryv.group({ name: "blog" });
    const props = blog.properties({ Name: property.string() });
    blog.schemas({
      Post: schema({
        headline: field(props.Name).renamedFrom("title"),
      }).facets({ storage: storage("articles").renamedFrom("posts") }),
    });
    const record = recordsFromState(
      dryv.app({ name: "blog" }).groups(blog).snapshot(),
      "/authoring/blog.ts",
    ).find((item) => item.kind === "schema" && item.name === "blog.Post");
    expect(record?.value).toMatchObject({
      fields: { headline: { renamed_from: "title" } },
      facets: { storage: { name: "articles", renamed_from: "posts" } },
    });
  });

  test("a nullable field predicate lowers on a unique index", () => {
    const geo = dryv.group({ name: "geo" });
    const props = geo.properties({
      Id: property.string.uuid(),
      Date: property.temporal.date(),
    });
    const revisions = schema({
      featureId: field(props.Id),
      validUntil: field(props.Date).nullable(),
    });
    const rules = geo.expressions({
      Current: revisions.check((row) => row.validUntil.isNull()),
    });
    geo.schemas({
      Revision: revisions.facets({
        storage: storage("revisions").unique("featureId").where(rules.Current),
      }),
    });
    const records = recordsFromState(
      dryv.app({ name: "geo" }).groups(geo).snapshot(),
      "/authoring/geo.ts",
    );
    expect(records.find((item) => item.kind === "schema")?.value).toMatchObject(
      {
        facets: {
          storage: {
            indexes: [
              {
                fields: ["featureId"],
                unique: true,
                where: { $ref: "#/expressions/geo.Current" },
              },
            ],
          },
        },
      },
    );
  });

  test("namespace, group default and money units lower to canonical IR", () => {
    const commerce = dryv
      .group({ name: "commerce" })
      .facets({ storage: { namespace: "commerce" } });
    const props = commerce.properties({
      Cents: property.number.money({ minorUnits: true, currency: "KES" }),
      Price: property.number.money({ precision: 12, scale: 2 }),
    });
    commerce.schemas({
      CartItem: schema({ unitPrice: field(props.Cents) }).facets({
        storage: storage("cart_items").namespace("orders"),
      }),
    });

    const records = recordsFromState(
      dryv.app({ name: "shop" }).groups(commerce).snapshot(),
      "/authoring/shop.ts",
    );
    const find = (kind: string, name: string) =>
      records.find((record) => record.kind === kind && record.name === name)
        ?.value as Record<string, unknown>;

    expect(find("group", "commerce").facets).toEqual({
      storage: { namespace: "commerce" },
    });
    expect(find("property-primitive", "commerce.Cents")).toEqual(
      expect.objectContaining({
        kind: "integer",
        format: "money",
        currency: "KES",
        minor_units: true,
      }),
    );
    expect(find("property-primitive", "commerce.Price")).toEqual(
      expect.objectContaining({ kind: "decimal", format: "money" }),
    );
    expect(
      (find("schema", "commerce.CartItem").facets as Record<string, unknown>)
        .storage,
    ).toEqual(
      expect.objectContaining({ name: "cart_items", namespace: "orders" }),
    );
  });

  test("money rejects mixed shapes", () => {
    expect(() =>
      property.number.decimal({
        precision: 12,
        scale: 2,
        format: "money",
        minorUnits: true,
      }),
    ).toThrow("minor units must be an integer");
  });
});

test("namespace, field, index and foreign-key descriptions lower without losing text", () => {
  const domain = dryv.group({ name: "domain" });
  const props = domain.properties({
    Id: property.string.uuid(),
    Name: property.string(),
  });
  const customers = schema({
    id: field(props.Id),
    name: field(props.Name).description("Customer's label"),
  })
    .description("Customers")
    .facets({
      storage: storage("customers")
        .namespace("domain")
        .store("main")
        .primaryKey("id")
        .indexes({ fields: ["name"], description: "Find names" }),
    });
  const schemas = domain.schemas({ Customer: customers });
  domain.schemas({
    Order: schema({
      id: field(props.Id),
      customerId: field(props.Id).relation({
        target: schemas.Customer.field("id"),
        cardinality: "many-to-one",
        description: "Order owner",
      }),
    }).facets({
      storage: storage("orders")
        .namespace("domain")
        .store("main")
        .primaryKey("id"),
    }),
  });
  const records = recordsFromState(
    dryv
      .app({ name: "proof" })
      .stores({
        main: { namespaceDescriptions: { domain: "Domain's records" } },
      })
      .groups(domain)
      .snapshot(),
    "/proof.ts",
  );
  expect(records.find((item) => item.kind === "store")?.value).toMatchObject({
    namespace_descriptions: { domain: "Domain's records" },
  });
  expect(
    records.find(
      (item) => item.kind === "schema" && item.name === "domain.Customer",
    )?.value,
  ).toMatchObject({
    description: "Customers",
    fields: { name: { description: "Customer's label" } },
    facets: { storage: { indexes: [{ description: "Find names" }] } },
  });
  expect(
    records.find(
      (item) => item.kind === "schema" && item.name === "domain.Order",
    )?.value,
  ).toMatchObject({
    fields: { customerId: { relation: { description: "Order owner" } } },
  });
});

test("partitioning is authored on schema storage and compiles through canonical contracts", () => {
  const records = dryv.group({ name: "records" });
  const props = records.properties({
    Id: property.string.uuid(),
    Day: property.temporal.date(),
  });
  records.schemas({
    Capture: schema({ id: field(props.Id), day: field(props.Day) })
      .role("entity")
      .facets({
        storage: storage("captures")
          .namespace("records")
          .store("main")
          .primaryKey("id", "day")
          .partitioning({
            strategy: "range",
            keys: ["day"],
            partitions: [],
            series: {
              start: "2026-01-01",
              end: "2027-01-01",
              unit: "month",
              name: "captures_{year}_{month}",
            },
          }),
      }),
  });
  const output = recordsFromState(
    dryv.app({ name: "proof" }).stores({ main: {} }).groups(records).snapshot(),
    "/proof.ts",
  );
  expect(output.find((item) => item.kind === "schema")?.value).toMatchObject({
    facets: {
      storage: {
        partitioning: {
          strategy: "range",
          keys: ["day"],
          partitions: [],
          series: { unit: "month", name: "captures_{year}_{month}" },
        },
      },
    },
  });
});

test("named composite constraints preserve their descriptions", () => {
  const records = dryv.group({ name: "records" });
  const props = records.properties({
    Id: property.string.uuid(),
    Country: property.string(),
  });
  const parents = records.schemas({
    Parent: schema({ id: field(props.Id), country: field(props.Country) })
      .role("entity")
      .facets({
        storage: storage("parents")
          .namespace("records")
          .store("main")
          .primaryKey("id", "country"),
      }),
  });
  records.schemas({
    Child: schema({
      id: field(props.Id),
      parentId: field(props.Id).relation({
        target: parents.Parent.field("id"),
        cardinality: "many-to-one",
      }),
      country: field(props.Country),
    })
      .role("entity")
      .facets({
        storage: storage("children")
          .namespace("records")
          .store("main")
          .primaryKey("id")
          .references("SameCountry", {
            fields: ["parentId", "country"],
            target: parents.Parent,
            targetFields: ["id", "country"],
          })
          .describeConstraint(
            "SameCountry",
            "Parent belongs to the same country",
          ),
      }),
  });
  const output = recordsFromState(
    dryv.app({ name: "proof" }).stores({ main: {} }).groups(records).snapshot(),
    "/proof.ts",
  );
  expect(
    output.find(
      (item) => item.kind === "schema" && item.name === "records.Child",
    )?.value,
  ).toMatchObject({
    facets: {
      storage: {
        constraints: [
          {
            kind: "references",
            fields: ["parentId", "country"],
            target_fields: ["id", "country"],
            description: "Parent belongs to the same country",
          },
        ],
      },
    },
  });
});

test("storage hooks retain operation identities and explicit execution boundaries", () => {
  const group = dryv.group({ name: "hooks" });
  const props = group.properties({ Text: property.string() });
  const calls = group.operations({
    Audit: operation().input({ id: props.Text }),
  });
  group.schemas({
    Item: schema({ id: field(props.Text) }).facets({
      storage: storage("items")
        .primaryKey("id")
        .hook("AuditInsert", {
          event: "insert",
          timing: "after",
          coverage: "managed-writes",
          operation: calls.Audit,
          inputs: { id: { source: "current", path: ["id"] } },
        }),
    }),
  });
  const record = recordsFromState(
    dryv.app({ name: "hooks" }).groups(group).snapshot(),
    "hooks.ts",
  ).find((item) => item.kind === "schema");
  expect(record?.value).toMatchObject({
    facets: {
      storage: {
        hooks: [
          {
            name: "AuditInsert",
            operation: { $ref: "#/operations/hooks.Audit" },
            timing: "after",
            coverage: "managed-writes",
          },
        ],
      },
    },
  });
});

test("unique null equality lowers explicitly and rejects nonunique indexes", () => {
  const group = dryv.group({ name: "nulls" });
  const p = group.properties({ Text: property.string() });
  group.schemas({
    Node: schema({ key: field(p.Text).nullable() }).facets({
      storage: storage("nodes").unique("key").nullsNotDistinct(),
    }),
  });
  const records = recordsFromState(
    dryv.app({ name: "proof" }).groups(group).snapshot(),
    "nulls.ts",
  );
  expect(records.find((item) => item.kind === "schema")?.value).toMatchObject({
    facets: {
      storage: {
        indexes: [{ fields: ["key"], unique: true, nulls_not_distinct: true }],
      },
    },
  });
  expect(() => storage("nodes").index("key").nullsNotDistinct()).toThrow(
    "unique",
  );
});

test("null-equality indexes have distinct fluent identities", () => {
  const value = storage("nodes")
    .unique("key")
    .nullsNotDistinct()
    .unique("key")
    .toState();
  expect(value.indexes).toHaveLength(2);
  expect(value.indexes?.[0]?.nullsNotDistinct).toBe(true);
  expect(value.indexes?.[1]?.nullsNotDistinct).toBeUndefined();
});

test("indexes(...) adds to earlier unique and index calls instead of replacing them", () => {
  const value = storage("accounts")
    .primaryKey("id")
    .unique("email")
    .index("name")
    .indexes({ fields: ["region", "code"], unique: true })
    .toState();
  expect(value.indexes?.map((item) => item.fields)).toEqual([
    ["email"],
    ["name"],
    ["region", "code"],
  ]);
  expect(value.indexes?.map((item) => item.unique)).toEqual([
    true,
    false,
    true,
  ]);
});

test("indexes(...) rejects a definition or a name that an earlier call already made", () => {
  expect(() =>
    storage("accounts")
      .unique("email")
      .indexes({ fields: ["email"], unique: true }),
  ).toThrow("duplicate storage index definition");
  expect(() =>
    storage("accounts")
      .indexes({ fields: ["email"], name: "by_key" })
      .indexes({ fields: ["name"], name: "by_key" }),
  ).toThrow("duplicate storage index name");
});

describe("index operator classes, full-text indexes, no-overlap predicates and geography", () => {
  function compileStorage(build: (open: unknown) => StorageFacet<string>) {
    const group = dryv.group({ name: "places" });
    const props = group.properties({
      Name: property.string(),
      Open: property.boolean(),
      Window: property.number.integer(),
    });
    const places = schema({
      name: field(props.Name),
      open: field(props.Open),
      from: field(props.Window),
      until: field(props.Window).nullable(),
    });
    const rules = group.expressions({
      IsOpen: places.check((row) => row.until.isNull()),
    });
    group.schemas({
      Place: places.facets({ storage: build(rules.IsOpen) as never }),
    });
    return recordsFromState(
      dryv.app({ name: "places" }).groups(group).snapshot(),
      "places.ts",
    ).find((item) => item.kind === "schema")
      ?.value as unknown as CompiledStorageSchema;
  }

  test("operator classes and full-text options lower to the contract", () => {
    const value = compileStorage(() =>
      storage("places")
        .primaryKey("name")
        .index("name")
        .opClass("text_pattern_ops")
        .fullText("name", "english"),
    );
    expect(value.facets.storage.indexes).toEqual([
      { fields: ["name"], operator_class: "text_pattern_ops" },
      { fields: ["name"], method: "gin", text_search: "english" },
    ]);
  });

  test("a no-overlap constraint can apply to the rows a predicate selects", () => {
    const value = compileStorage((open) =>
      storage("places")
        .primaryKey("name")
        .noOverlap("OneOpen", {
          scope: ["name"],
          from: "from",
          until: "until",
          where: open as never,
        }),
    );
    expect(value.facets.storage.constraints[0]).toMatchObject({
      kind: "no-overlap",
      where: { $ref: "#/expressions/places.IsOpen" },
    });
  });

  test("a full-text index is checked at authoring time", () => {
    expect(() =>
      storage("p").fullText("a", "english", "brin" as never),
    ).toThrow("full-text");
    expect(() => storage("p").fullText("a", "English Config")).toThrow(
      "identifier",
    );
    expect(() =>
      storage("p").indexes({
        fields: ["a"],
        method: "gin",
        textSearch: "english",
        operatorClass: "gin_trgm_ops",
      }),
    ).toThrow("full-text");
    expect(() => storage("p").opClass("x")).toThrow("must follow");
  });
});

test("geometry targets may be geography", () => {
  const group = dryv.group({ name: "geo" });
  const props = group.properties({ Name: property.string() });
  group.schemas({
    Spot: schema({
      name: field(props.Name),
      area: field(geometry({ shape: "point", srid: 4326, geography: true })),
    }),
  });
  const value = recordsFromState(
    dryv.app({ name: "geo" }).groups(group).snapshot(),
    "geo.ts",
  ).find((item) => item.kind === "schema")
    ?.value as unknown as CompiledGeometrySchema;
  expect(value.fields.area.geometry).toEqual({
    shape: "point",
    srid: 4326,
    geography: true,
  });
});
