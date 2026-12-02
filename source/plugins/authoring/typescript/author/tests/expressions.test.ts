import { describe, expect, test } from "bun:test";

import { context, dryv, duration, expression, value } from "#root/src/index";

describe("registered expressions", () => {
  test("group registration returns lightweight expression refs", () => {
    const users = dryv.group({ name: "users" });
    const definition = expression.equal(
      context("user", "status"),
      value("active"),
    );
    const expressions = users.expressions({ IsActive: definition });

    expect(expressions.IsActive.kind).toBe("expression");
    expect(expressions.IsActive.identity).toBe(definition.identity);
    expect("toState" in expressions.IsActive).toBe(false);

    const state = dryv.app({ name: "app" }).groups(users).snapshot();
    expect(state.expressions.users?.IsActive?.value).toEqual({
      operator: "equal",
      left: { context: "user", path: ["status"] },
      right: { value: "active" },
    });
  });

  test("permits the same local expression name in different groups", () => {
    const users = dryv.group({ name: "users" });
    const payments = dryv.group({ name: "payments" });
    users.expressions({ IsAllowed: value(true) });
    payments.expressions({ IsAllowed: value(false) });

    const state = dryv.app({ name: "app" }).groups(users, payments).snapshot();
    expect(state.expressions.users?.IsAllowed?.value).toEqual({ value: true });
    expect(state.expressions.payments?.IsAllowed?.value).toEqual({
      value: false,
    });
  });

  test("supports the closed canonical expression forms", () => {
    const shared = dryv.group({ name: "shared" });
    const sharedExpressions = shared.expressions({
      CurrentTime: expression.now(),
      TwoHours: duration({ hours: 2 }),
    });
    const sharedTemporalExpressions = shared.expressions({
      CurrentZonedTime: expression.inTimeZone(
        sharedExpressions.CurrentTime,
        "Africa/Nairobi",
      ),
    });

    const users = dryv.group({ name: "users" });
    users.expressions({
      Compare: expression.lessThanOrEqual(
        context("user", "createdAt"),
        sharedExpressions.CurrentTime,
      ),
      Arithmetic: expression.divide(
        expression.multiply(value(4), value(3)),
        value(2),
      ),
      Both: expression.and(
        expression.equal(value(1), value(1)),
        expression.equal(value("active"), value("active")),
      ),
      Logical: expression.not(
        expression.or(
          expression.equal(context("user", "status"), value("blocked")),
          expression.equal(context("user", "status"), value("deleted")),
        ),
      ),
      Zoned: expression.inTimeZone(
        sharedExpressions.CurrentTime,
        "Africa/Nairobi",
      ),
      Day: expression.date(sharedTemporalExpressions.CurrentZonedTime),
      Clock: expression.time(sharedTemporalExpressions.CurrentZonedTime),
      LocalDateTime: expression.dateTime(
        sharedTemporalExpressions.CurrentZonedTime,
      ),
      Instant: expression.instant(sharedExpressions.CurrentTime),
      YearMonth: expression.yearMonth(
        sharedTemporalExpressions.CurrentZonedTime,
      ),
      HasDuration: expression.equal(
        sharedExpressions.TwoHours,
        duration({ minutes: 120 }),
      ),
    });

    const state = dryv.app({ name: "app" }).groups(shared, users).snapshot();
    expect(state.expressions.users?.Compare?.value).toEqual({
      operator: "less-than-or-equal",
      left: { context: "user", path: ["createdAt"] },
      right: sharedExpressions.CurrentTime.ref(),
    });
    expect(state.expressions.users?.Arithmetic?.value).toEqual({
      operator: "divide",
      values: [
        {
          operator: "multiply",
          values: [{ value: 4 }, { value: 3 }],
        },
        { value: 2 },
      ],
    });
    expect(state.expressions.users?.Both?.value).toEqual({
      operator: "and",
      values: [
        {
          operator: "equal",
          left: { value: 1 },
          right: { value: 1 },
        },
        {
          operator: "equal",
          left: { value: "active" },
          right: { value: "active" },
        },
      ],
    });
    expect(state.expressions.users?.Zoned?.value).toEqual({
      function: "in-time-zone",
      value: sharedExpressions.CurrentTime.ref(),
      timeZone: "Africa/Nairobi",
    });
    expect(state.expressions.shared?.CurrentZonedTime?.value).toEqual({
      function: "in-time-zone",
      value: sharedExpressions.CurrentTime.ref(),
      timeZone: "Africa/Nairobi",
    });
    expect(state.expressions.shared?.TwoHours?.value).toEqual({
      duration: { hours: 2 },
    });
  });

  test("rejects invalid expression leaves", () => {
    expect(() => context(" ")).toThrow("expression context must not be empty");
    expect(() => context("user", "")).toThrow(
      "expression context path segment must not be empty",
    );
    expect(() => duration({ hours: 0 })).toThrow(
      "expression duration requires at least one positive unit",
    );
    expect(() => duration({ minutes: -1 })).toThrow(
      "expression duration minutes must be a non-negative integer",
    );
  });
});
