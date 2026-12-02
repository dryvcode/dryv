import type {
  AuthorDeclarationState,
  AuthorSourceLocation,
} from "#/contracts/index";
import { requirePresent } from "#/foundation/metadata";

export function sortedObject<T>(
  values: ReadonlyMap<string, T>,
): Record<string, T> {
  const result: Record<string, T> = {};
  for (const key of [...values.keys()].sort())
    result[key] = requirePresent(values.get(key), `snapshot entry ${key}`);
  return result;
}

export function originMap(
  map: ReadonlyMap<string, AuthorDeclarationState>,
): Record<string, AuthorSourceLocation> {
  const result: Record<string, AuthorSourceLocation> = {};
  for (const [name, value] of [...map.entries()].sort(([a], [b]) =>
    a.localeCompare(b),
  )) {
    if (value.origin !== undefined) result[name] = value.origin;
  }
  return result;
}
