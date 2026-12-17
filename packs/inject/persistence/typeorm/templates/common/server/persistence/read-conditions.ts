/**
 * Building blocks the generated use cases combine into one typed query. They know nothing about a
 * contract: each call is written out per operation, column by column.
 */

import { BadRequestException } from "@nestjs/common";

export interface Condition {
  readonly sql: string;
  readonly values: Readonly<Record<string, unknown>>;
}

/** A condition, or nothing when the request left its value out. */
export type Maybe = Condition | undefined;

export type Comparison = "=" | "<>" | "<" | "<=" | ">" | ">=";

export function compare(
  column: string,
  operator: Comparison,
  key: string,
  value: unknown,
): Maybe {
  if (value === undefined) return undefined;
  return { sql: `${column} ${operator} :${key}`, values: { [key]: value } };
}

/** `in` (or `not in`) over a list; nothing is in an empty list and everything is outside it. */
export function membership(
  column: string,
  negate: boolean,
  key: string,
  values: readonly unknown[] | undefined,
): Maybe {
  if (values === undefined) return undefined;
  if (values.length === 0) return { sql: negate ? "1 = 1" : "1 = 0", values: {} };
  return {
    sql: `${column} ${negate ? "NOT IN" : "IN"} (:...${key})`,
    values: { [key]: [...values] },
  };
}

export type TextMatch = "contains" | "starts-with" | "ends-with";

export function escapeLike(text: string): string {
  return text.replace(/\\/g, "\\\\").replace(/%/g, "\\%").replace(/_/g, "\\_");
}

export function textMatch(
  column: string,
  kind: TextMatch,
  key: string,
  value: string | undefined,
): Maybe {
  if (value === undefined) return undefined;
  const escaped = escapeLike(value);
  const pattern =
    kind === "starts-with" ? `${escaped}%` : kind === "ends-with" ? `%${escaped}` : `%${escaped}%`;
  return { sql: `${column} LIKE :${key}`, values: { [key]: pattern } };
}

export function emptiness(column: string, isNull: boolean): Condition {
  return { sql: `${column} IS ${isNull ? "" : "NOT "}NULL`, values: {} };
}

function present(items: readonly Maybe[]): Condition[] {
  return items.filter((item): item is Condition => item !== undefined);
}

function merge(items: readonly Condition[]): Record<string, unknown> {
  return Object.assign({}, ...items.map((item) => item.values));
}

/** Every condition that was sent; nothing when none was. */
export function allOf(items: readonly Maybe[]): Maybe {
  const kept = present(items);
  if (kept.length === 0) return undefined;
  return {
    sql: kept.map((item) => `(${item.sql})`).join(" AND "),
    values: merge(kept),
  };
}

/** At least one condition that was sent; nothing when none was. */
export function anyOf(items: readonly Maybe[]): Maybe {
  const kept = present(items);
  if (kept.length === 0) return undefined;
  return {
    sql: kept.map((item) => `(${item.sql})`).join(" OR "),
    values: merge(kept),
  };
}

export function negate(item: Maybe): Maybe {
  if (item === undefined) return undefined;
  return { sql: `NOT (${item.sql})`, values: item.values };
}

/** A caller's size or page, kept inside what the read allows. */
export function bounded(
  value: number | undefined,
  fallback: number | undefined,
  least: number,
  most: number,
  name: string,
): number {
  const chosen = value ?? fallback;
  if (chosen === undefined) throw new RangeError(`${name} is required`);
  return Math.min(Math.max(Math.trunc(chosen), least), most);
}

/** One page of a cursor-paged read: the rows after the cursor in the read's final order. */
export function keysetAfter(
  orders: ReadonlyArray<readonly [string, "ASC" | "DESC"]>,
  cursor: readonly unknown[],
): Condition {
  if (cursor.length !== orders.length) throw new BadRequestException("Invalid cursor.");
  const branches: string[] = [];
  const values: Record<string, unknown> = {};
  orders.forEach(([column, direction], index) => {
    const parts = orders
      .slice(0, index)
      .map(([earlier], position) => `${earlier} = :k${position}`);
    parts.push(`${column} ${direction === "ASC" ? ">" : "<"} :k${index}`);
    branches.push(`(${parts.join(" AND ")})`);
    values[`k${index}`] = cursor[index];
  });
  return { sql: `(${branches.join(" OR ")})`, values };
}

export function encodeCursor(values: readonly unknown[]): string {
  return Buffer.from(JSON.stringify(values), "utf8").toString("base64url");
}

export function decodeCursor(text: string | undefined): unknown[] | undefined {
  if (text === undefined || text === "") return undefined;
  try {
    const parsed: unknown = JSON.parse(Buffer.from(text, "base64url").toString("utf8"));
    if (Array.isArray(parsed)) return parsed;
  } catch {
    // Falls through to the refusal below.
  }
  throw new BadRequestException("Invalid cursor.");
}
