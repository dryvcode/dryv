import { describe, expect, test } from "bun:test";
import {
  SchemaRef,
  dryv,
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
} from "@dryvcode/author";

import { RegistryIndex } from "#/mapping/context/resolver";
import { recordsFromState } from "#/mapping/document";
import { validateAuthorState } from "#/validation/state";

function fullState() {
  const core = dryv
    .group({ name: "core" })
    .description("core domain")
    .tags("domain", "backend")
    .explain("info", "Core authored scope");

  const base = core.properties({
    Id: property.string.uuid(),
    Name: property.string(),
    Count: property.number.nonNegativeInteger(),
    Status: property.enum(["open", "closed"]).ordered(),
  });

  core.properties({
    Coordinates: property.composite({
      x: field(base.Count)
        .optional()
        .tags("coordinate")
        .explain("usage", "Optional horizontal coordinate"),
      opaque: field(unknown()).optional(),
    }),
  });

  const entities = core.schemas({
    Entity: schema({ id: field(base.Id) }).abstract(),
  });

  const lookup = core.operations({
    StatusOptions: operation().output(base.Status),
  });

  const policies = core.policies({
    CanRead: policy()
      .custom()
      .tags("authorization")
      .explain("security", "Controls read access"),
  });

  const users = core.schemas({
    User: schema({
      id: field(base.Id).system().tags("identifier"),
      name: field(base.Name)
        .optional()
        .nullable()
        .query({ filter: "*", sort: true, search: true }),
      ownerId: field(base.Id).relation({
        target: () => entities.Entity.field("id"),
        cardinality: relation.manyToOne(),
        onDelete: relation.restrict(),
      }),
      status: field(base.Status).sources({
        choices: source.options(lookup.StatusOptions).output(),
      }),
      opaque: field(unknown()).optional(),
    })
      .description("User schema")
      .tags("entity")
      .explain("info", "Canonical user meaning")
      .facets({
        storage: storage("users")
          .primaryKey("id")
          .indexes({ fields: ["status"] }),
      }),
  });

  core.schemas({
    UserRead: schema({
      note: field(base.Name).optional(),
    }).projection(
      projection(users.User)
        .purpose("read")
        .policies(policies.CanRead)
        .pick("id", "name")
        .rename({ name: "displayName" })
        .usage({ displayName: { optional: true } }),
    ),
  });

  return dryv
    .app({ name: "all" })
    .tags("application")
    .explain("info", "Root application")
    .groups(core)
    .snapshot();
}

function recordValue(
  kind: string,
  name: string,
): Record<string, unknown> | undefined {
  const record = recordsFromState(fullState(), "/authoring/app.ts").find(
    (item) => item.kind === kind && item.name === name,
  );
  return record?.value as Record<string, unknown> | undefined;
}

describe("hardened explicit mapping", () => {
  test("accepts the scoped Author representation", () => {
    expect(() => validateAuthorState(fullState())).not.toThrow();
  });

  test("does not emit retired root records", () => {
    const kinds: readonly string[] = recordsFromState(
      fullState(),
      "/authoring/app.ts",
    ).map((record) => record.kind);
    expect(kinds).not.toContain("source");
    expect(kinds).not.toContain("storage");
    expect(kinds).not.toContain("exposure");
    expect(kinds).not.toContain("presentation");
    expect("presentations" in fullState()).toBe(false);
  });

  test("qualifies declarations while keeping group identity flat", () => {
    const records = recordsFromState(fullState(), "/authoring/app.ts");
    expect(records.find((record) => record.kind === "group")?.name).toBe(
      "core",
    );
    expect(
      records
        .filter((record) => record.kind === "schema")
        .map((record) => record.name),
    ).toEqual(["core.Entity", "core.User", "core.UserRead"]);
    expect(records.find((record) => record.kind === "operation")?.name).toBe(
      "core.StatusOptions",
    );
  });

  test("emits flat composite field usage and field metadata", () => {
    const composite = recordValue("property-composite", "core.Coordinates");
    expect(composite?.fields).toEqual({
      opaque: {
        kind: "unknown",
        optional: true,
      },
      x: {
        kind: "property",
        $ref: "#/properties/primitives/core.Count",
        optional: true,
        tags: ["coordinate"],
        explanations: [
          { kind: "usage", text: "Optional horizontal coordinate" },
        ],
      },
    });
  });

  test("resolves query capabilities and canonical operator spelling", () => {
    const user = recordValue("schema", "core.User");
    const fields = user?.fields as Record<string, Record<string, unknown>>;
    expect(fields.name?.query).toEqual({
      filter: [
        "contains",
        "ends-with",
        "equal",
        "exists",
        "in",
        "is-not-null",
        "is-null",
        "not-equal",
        "not-exists",
        "not-in",
        "starts-with",
      ],
      search: true,
      sort: true,
    });
  });

  test("emits effective relation refs and field-local positional sources", () => {
    const user = recordValue("schema", "core.User");
    const fields = user?.fields as Record<string, Record<string, unknown>>;
    expect(fields.ownerId?.relation).toEqual({
      target: { $ref: "#/schemas/core.Entity", field: "id" },
      cardinality: "many-to-one",
      on_delete: "restrict",
    });
    expect(fields.status?.sources).toEqual({
      choices: {
        purpose: "options",
        output: {
          $ref: "#/operations/core.StatusOptions",
          direction: "output",
        },
      },
    });
  });

  test("emits storage only as a schema facet", () => {
    const user = recordValue("schema", "core.User");
    expect(user?.facets).toEqual({
      storage: {
        name: "users",
        kind: "persistent",
        primary_key: ["id"],
        indexes: [{ fields: ["status"] }],
      },
    });
  });

  test("expands projection selectors into explicit canonical fields", () => {
    const read = recordValue("schema", "core.UserRead");
    expect(read?.projection).toEqual({
      source: { $ref: "#/schemas/core.User" },
      purpose: "read",
      policies: [{ $ref: "#/policies/core.CanRead" }],
      fields: {
        displayName: { from: "name", optional: true },
        id: { from: "id" },
      },
    });
  });

  test("emits semantic metadata only on supported hardened contracts", () => {
    expect(recordValue("group", "core")).toEqual(
      expect.objectContaining({
        tags: ["backend", "domain"],
        explanations: [{ kind: "info", text: "Core authored scope" }],
      }),
    );
    expect(recordValue("policy", "core.CanRead")).toEqual(
      expect.objectContaining({
        tags: ["authorization"],
        explanations: [{ kind: "security", text: "Controls read access" }],
      }),
    );
  });

  test("preserves authored identifiers while normalizing Dryv vocabulary", () => {
    const user = recordValue("schema", "core.User");
    const fields = user?.fields as Record<string, Record<string, unknown>>;
    expect(fields.ownerId).not.toHaveProperty("on_delete");
    expect(fields.ownerId?.relation).toHaveProperty("on_delete", "restrict");
  });

  test("rejects unregistered declaration references", () => {
    const state = fullState();
    const user = state.schemas.core?.User;
    if (user === undefined) throw new Error("missing fixture user");
    const invalid = {
      ...state,
      schemas: {
        ...state.schemas,
        core: {
          ...state.schemas.core,
          User: {
            ...user,
            extends: new SchemaRef(Symbol("unregistered")).ref(),
          },
        },
      },
    };
    expect(() => new RegistryIndex(invalid)).toThrow(
      "unregistered schema declaration reference",
    );
  });

  test("rejects duplicate declaration identities in malformed state", () => {
    const state = fullState();
    const name = state.primitives.core?.Name;
    if (name === undefined) throw new Error("missing fixture Name");
    const invalid = {
      ...state,
      primitives: {
        ...state.primitives,
        core: {
          ...state.primitives.core,
          Alias: name,
        },
      },
    };
    expect(() => new RegistryIndex(invalid)).toThrow(
      "declaration registered as both",
    );
  });
});

test("a snapshot from an older author SDK says to update it instead of only naming a registry", () => {
  expect(() =>
    validateAuthorState({ ...fullState(), stores: [] } as never),
  ).toThrow("older than this compiler");
});
