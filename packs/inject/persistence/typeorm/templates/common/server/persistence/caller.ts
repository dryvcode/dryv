import { ForbiddenException } from "@nestjs/common";

/**
 * Who is calling: the values the operation's policies produced for this request, by policy and
 * name. The controller layer fills it after authentication; a use case only reads from it.
 */
export interface Caller {
  readonly trusted: Readonly<
    Record<string, Readonly<Record<string, string | number | boolean>>>
  >;
}

/** A value a policy produced, or a refusal when the caller has none (never a silent default). */
export function trusted(
  caller: Caller,
  policy: string,
  name: string,
): string | number | boolean {
  const value = caller.trusted[policy]?.[name];
  if (value === undefined || (typeof value === "string" && value.trim() === "")) {
    throw new ForbiddenException();
  }
  return value;
}
