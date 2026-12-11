import { describe, expect, test } from "bun:test";

import {
  dryv,
  expression,
  field,
  property,
  schema,
  storage,
} from "@dryvcode/author";

import { recordsFromState } from "#/index";

interface CompiledSubscription {
  facets: {
    storage: { indexes: readonly { where: { $ref: string } }[] };
  };
}

describe("schema invariants", () => {
  test("compiles storage index predicates to expression refs", () => {
    const commerce = dryv.group({ name: "commerce" });
    const props = commerce.properties({ Status: property.string() });
    const rules = commerce.expressions({
      Active: expression.equal(
        expression.context("value", "status"),
        expression.value("active"),
      ),
    });
    commerce.schemas({
      Subscription: schema({ status: field(props.Status) }).facets({
        storage: storage("subscriptions").indexes({
          fields: ["status"],
          unique: true,
          where: rules.Active,
        }),
      }),
    });

    const records = recordsFromState(
      dryv.app({ name: "shop" }).groups(commerce).snapshot(),
      "/authoring/shop.ts",
    );
    const subscription = records.find(
      (record) =>
        record.kind === "schema" && record.name === "commerce.Subscription",
    )?.value as unknown as CompiledSubscription;
    expect(subscription.facets.storage.indexes[0]?.where).toEqual({
      $ref: "#/expressions/commerce.Active",
    });
  });

  test("lower to named rules that read the value context", () => {
    const commerce = dryv.group({ name: "commerce" });
    const props = commerce.properties({ Count: property.number.integer() });
    const rules = commerce.expressions({
      QuantityPositive: expression.greaterThan(
        expression.context("value", "quantity"),
        expression.value(0),
      ),
    });
    commerce.schemas({
      CartItem: schema({ quantity: field(props.Count) }).invariant(
        "quantityPositive",
        rules.QuantityPositive,
        { message: "Quantity must be positive" },
      ),
    });

    const records = recordsFromState(
      dryv.app({ name: "shop" }).groups(commerce).snapshot(),
      "/authoring/shop.ts",
    );
    const cartItem = records.find(
      (record) =>
        record.kind === "schema" && record.name === "commerce.CartItem",
    )?.value as Record<string, unknown>;

    expect(cartItem.invariants).toEqual([
      {
        name: "quantityPositive",
        rule: { $ref: "#/expressions/commerce.QuantityPositive" },
        message: "Quantity must be positive",
      },
    ]);
  });

  test("reject duplicate names", () => {
    const rules = dryv
      .group({ name: "core" })
      .expressions({ Always: expression.value(true) });
    expect(() =>
      schema({})
        .invariant("same", rules.Always)
        .invariant("same", rules.Always),
    ).toThrow("duplicate invariant");
  });
});
