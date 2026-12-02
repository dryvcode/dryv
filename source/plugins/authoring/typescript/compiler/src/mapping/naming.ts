import { CompilerError, ErrorCode } from "#/errors";

export const QUALIFICATION_SEPARATOR = ".";

export function qualify(group: string, name: string): string {
  if (!group || !name) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      "qualified declaration names require non-empty group and local names",
    );
  }
  if (
    group.split(QUALIFICATION_SEPARATOR).some((part) => !part) ||
    name.includes(QUALIFICATION_SEPARATOR)
  ) {
    throw new CompilerError(
      ErrorCode.REPRESENTATION_INVALID,
      "group components must be non-empty and local names must not contain '.'",
    );
  }
  return `${group}${QUALIFICATION_SEPARATOR}${name}`;
}
