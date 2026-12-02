import { describe, expect, test } from "bun:test";
import { dryv, field, property } from "@dryvcode/author";

import { recordsFromState } from "#/mapping/document";

describe("registered generic refs", () => {
  test("validates generic application arity at the compiler boundary", () => {
    const shared = dryv.group({ name: "shared" });
    const generic = shared.properties({
      Box: property.generic.define((T) =>
        property.composite({ value: field(T) }),
      ),
    });

    shared.properties({
      Broken: property.generic.apply(generic.Box, []),
    });

    const state = dryv.app({ name: "arity" }).groups(shared).snapshot();
    expect(() => recordsFromState(state, "/authoring/arity.ts")).toThrow(
      "generic application shared.Box expected 1 argument(s), received 0",
    );
  });

  test("rejects applying an already-applied generic", () => {
    const shared = dryv.group({ name: "shared" });
    const values = shared.properties({ Text: property.string() });
    const generic = shared.properties({
      Box: property.generic.define((T) =>
        property.composite({ value: field(T) }),
      ),
    });
    const applied = shared.properties({
      TextBox: property.generic.apply(generic.Box, [values.Text]),
    });

    shared.properties({
      Broken: property.generic.apply(applied.TextBox, [values.Text]),
    });

    const state = dryv
      .app({ name: "generic-target" })
      .groups(shared)
      .snapshot();
    expect(() =>
      recordsFromState(state, "/authoring/generic-target.ts"),
    ).toThrow(
      "generic application target shared.TextBox is not a generic definition",
    );
  });
});
