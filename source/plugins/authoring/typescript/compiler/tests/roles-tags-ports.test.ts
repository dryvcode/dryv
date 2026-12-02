import { describe, expect, test } from "bun:test";

import {
  dryv,
  field,
  http,
  operation,
  outputFrom,
  part,
  path,
  property,
  respond,
  schema,
  surface,
  view,
} from "@dryvcode/author";

import { recordsFromState } from "#/index";

describe("decision 0012 lowering", () => {
  test("roles, universal tags, named ports and one facet per kind", () => {
    const core = dryv.group({ name: "core" });
    const ids = core.properties({
      Id: property.string.uuid().tags("identity"),
    });
    const models = core.schemas({
      User: schema({ id: field(ids.Id) }).role("entity"),
    });
    const getUser = operation()
      .tags("public")
      .input({ userId: ids.Id })
      .output(models.User);
    getUser.facets({
      http: http("GET", "/users/{id}")
        .input(getUser.in.userId, path("id"))
        .output(getUser.out, respond(200)),
    });
    const ops = core.operations({ GetUser: getUser });
    const surfaces = core.surfaces({ Web: surface.web().tags("public") });
    core.views({
      UserDetail: view()
        .role("detail")
        .tags("admin")
        .parts({
          user: part.present(outputFrom(ops.GetUser.out)).tags("primary"),
        })
        .presentation("web", surfaces.Web),
    });

    const records = recordsFromState(
      dryv.app({ name: "roles" }).groups(core).snapshot(),
      "/authoring/roles.ts",
    );
    const find = (kind: string, name: string) =>
      records.find((record) => record.kind === kind && record.name === name)
        ?.value;

    expect(find("schema", "core.User")).toEqual(
      expect.objectContaining({ role: "entity" }),
    );
    expect(find("property-primitive", "core.Id")).toEqual(
      expect.objectContaining({ tags: ["identity"] }),
    );
    expect(find("operation", "core.GetUser")).toEqual(
      expect.objectContaining({
        tags: ["public"],
        input: {
          fields: [
            {
              name: "userId",
              value: { $ref: "#/properties/primitives/core.Id" },
            },
          ],
        },
        output: { value: { $ref: "#/schemas/core.User" } },
        facets: {
          http: expect.objectContaining({ method: "GET", path: "/users/{id}" }),
        },
      }),
    );
    const viewRecord = find("view", "core.UserDetail") as Record<
      string,
      unknown
    >;
    expect(viewRecord.role).toBe("detail");
    expect(viewRecord.tags).toEqual(["admin"]);
    expect(
      (viewRecord.parts as Record<string, Record<string, unknown>>).user?.tags,
    ).toEqual(["primary"]);
    expect(find("surface", "core.Web")).toEqual(
      expect.objectContaining({ tags: ["public"] }),
    );
  });

  test("a facet must be declared under its own kind", () => {
    expect(() =>
      operation().facets({ websocket: http("GET", "/x") as never }),
    ).toThrow("facets.websocket must be a websocket facet");
  });
});
