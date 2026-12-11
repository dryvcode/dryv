// Shared rules used by the generated schemas. They follow Dryv's definition of each constraint.
import { z } from "zod";

const matches = (pattern: RegExp) => (value: string) => pattern.test(value);

/** One predicate per string format. */
export const formats = {
  uuid: matches(
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i,
  ),
  ulid: matches(/^[0-9A-HJKMNP-TV-Z]{26}$/),
  email: matches(/^[^@\s]+@[^@\s]+\.[^@\s]+$/),
  url: matches(/^[a-z][a-z0-9+.-]*:\/\/[^/?#\s]+/i),
  uri: matches(/^[a-z][a-z0-9+.-]*:/i),
  hostname: matches(
    /^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$/i,
  ),
  ipv4: (value: string) => z.ipv4().safeParse(value).success,
  ipv6: (value: string) => z.ipv6().safeParse(value).success,
  e164: matches(/^\+[1-9][0-9]{1,14}$/),
  slug: matches(/^[a-z0-9]+(?:-[a-z0-9]+)*$/),
  hexColor: matches(/^#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$/i),
  base64: (value: string) => z.base64().safeParse(value).success,
  hex: matches(/^(?:[0-9a-f]{2})+$/i),
  jwt: matches(/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/),
  semver: matches(
    /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$/,
  ),
  mimeType: matches(/^[A-Za-z0-9!#$&^_.+-]+\/[A-Za-z0-9!#$&^_.+-]+$/),
  languageTag: matches(/^[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*$/),
  countryCode: matches(/^[A-Z]{2}$/),
  currencyCode: matches(/^[A-Z]{3}$/),
  fileName: (value: string) =>
    !["", ".", ".."].includes(value) && !/[/\\]/.test(value),
  json: (value: string) => {
    try {
      JSON.parse(value);
      return true;
    } catch {
      return false;
    }
  },
  regex: (value: string) => {
    try {
      new RegExp(value);
      return true;
    } catch {
      return false;
    }
  },
};

// Length counts characters (code points), as the server does, not UTF-16 units.
export const minLength = (limit: number) => (value: string) =>
  [...value].length >= limit;
export const maxLength = (limit: number) => (value: string) =>
  [...value].length <= limit;

export const startsWithAny = (prefixes: string[]) => (value: string) =>
  prefixes.some((prefix) => value.startsWith(prefix));
export const endsWithAny = (suffixes: string[]) => (value: string) =>
  suffixes.some((suffix) => value.endsWith(suffix));
export const matchesAny = (patterns: string[]) => (value: string) =>
  patterns.some((pattern) => new RegExp(pattern).test(value));
export const matchesNone = (patterns: string[]) => (value: string) =>
  !matchesAny(patterns)(value);

/** At most `precision` digits in total, at most `scale` of them after the point. */
export const decimal =
  (precision: number, scale: number) => (value: number) => {
    const [mantissa = "", exponent = "0"] = Math.abs(value)
      .toString()
      .split("e");
    const [whole = "", fraction = ""] = mantissa.split(".");
    const fractional = Math.max(fraction.length - Number(exponent), 0);
    const integral = Math.max(
      (whole === "0" ? 0 : whole.length) + Number(exponent),
      0,
    );
    return fractional <= scale && integral + fractional <= precision;
  };

/** Invariant rules made of groups: one whole group must hold, or one comparison of each. */
export const grouped = (
  form: "any-of-all" | "all-of-any",
  groups: boolean[][],
) =>
  form === "any-of-all"
    ? groups.some((group) => group.every(Boolean))
    : groups.every((group) => group.some(Boolean));
