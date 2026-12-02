import { CompilerError, ErrorCode, requirePresent } from "#/errors";
import { AUTHOR_COMPATIBILITY, AUTHOR_REPRESENTATION } from "#/version";

function parseVersion(value: string): readonly number[] {
  const matched = value
    .trim()
    .replace(/^v/, "")
    .match(/^\d+(?:\.\d+)*/)?.[0];
  return matched === undefined ? [] : matched.split(".").map(Number);
}

function compare(left: string, right: string): number {
  const a = parseVersion(left);
  const b = parseVersion(right);
  if (a.length === 0 || b.length === 0) return Number.NaN;
  for (let index = 0; index < Math.max(a.length, b.length); index += 1) {
    const difference = (a[index] ?? 0) - (b[index] ?? 0);
    if (difference !== 0) return difference < 0 ? -1 : 1;
  }
  return 0;
}

export function satisfiesVersion(version: string, constraint: string): boolean {
  for (const clause of constraint.trim().split(/[ ,]+/).filter(Boolean)) {
    const match = clause.match(/^(>=|<=|==|=|>|<)?(\d+(?:\.\d+)*)$/);
    if (match === null) return false;
    const operator = match[1] ?? "=";
    const target = requirePresent(match[2], "version range target");
    const compared = compare(version, target);
    if (Number.isNaN(compared)) return false;
    if (operator === ">=" && compared < 0) return false;
    if (operator === "<=" && compared > 0) return false;
    if (operator === ">" && compared <= 0) return false;
    if (operator === "<" && compared >= 0) return false;
    if ((operator === "=" || operator === "==") && compared !== 0) return false;
  }
  return true;
}

export function validateAuthorCompatibility(
  authorVersion: string,
  representationVersion: string,
): void {
  if (representationVersion !== AUTHOR_REPRESENTATION) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_UNSUPPORTED,
      `TypeScript Author representation ${representationVersion} is incompatible with compiler representation ${AUTHOR_REPRESENTATION}`,
    );
  }
  if (!satisfiesVersion(authorVersion, AUTHOR_COMPATIBILITY)) {
    throw new CompilerError(
      ErrorCode.VERSION_UNSUPPORTED,
      `TypeScript Author ${authorVersion} does not satisfy compiler compatibility ${AUTHOR_COMPATIBILITY}`,
    );
  }
}
