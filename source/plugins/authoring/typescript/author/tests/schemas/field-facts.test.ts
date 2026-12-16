import { describe, expect, test } from "bun:test";
import { dryv, field, property } from "#/index";

describe("field facts", () => {
  const users = dryv.group({ name: "users" });
  const ids = users.properties({
    Id: property.string.uuid(),
    Hash: property.string(),
  });

  test("context and transition mutations", () => {
    expect(field(ids.Id).context().toState()).toEqual(
      expect.objectContaining({ mutation: "context" }),
    );
    expect(field(ids.Id).transition().toState()).toEqual(
      expect.objectContaining({ mutation: "transition" }),
    );
  });

  test("find select", () => {
    expect(field(ids.Hash).find({ select: "never" }).toState()).toEqual(
      expect.objectContaining({ find: { select: "never" } }),
    );
    expect(
      field(ids.Hash).find({ select: "default", sort: true }).toState(),
    ).toEqual(
      expect.objectContaining({ find: { sort: true, select: "default" } }),
    );
    expect(() => field(ids.Hash).find({ select: "always" as never })).toThrow(
      "find select",
    );
  });
});
