import type {
  DatabaseFailureState,
  HttpFailureState,
  MutationState,
} from "#/contracts/index";
import type { FailureRef } from "#/foundation/ref";
import type { Representation } from "#/interfaces/representation";

export interface FailureDefaults {
  readonly writes?: FailureProfile;
}

export class FailureProfile {
  readonly httpMappings: HttpFailureState[] = [];
  readonly databaseMappings: DatabaseFailureState[] = [];

  http(...mappings: readonly HttpFailureState[]): this {
    this.httpMappings.push(...mappings);
    return this;
  }

  database(...mappings: readonly DatabaseFailureState[]): this {
    this.databaseMappings.push(...mappings);
    return this;
  }
}

export const failureProfile = (): FailureProfile => new FailureProfile();

export function mapFailure(
  failure: FailureRef,
  status: number,
  representation?: Representation,
): HttpFailureState {
  if (!Number.isInteger(status) || status < 100 || status > 599) {
    throw new TypeError("HTTP failure status must be between 100 and 599");
  }
  return {
    failure: failure.ref(),
    status,
    ...(representation ? { representation: representation.toState() } : {}),
  };
}

export function mergeFailureMappings<T, K>(
  defaults: readonly T[],
  local: readonly T[],
  key: (mapping: T) => K,
  equivalent: (left: T, right: T) => boolean,
): T[] {
  const explicit = new Set(local.map(key));
  const inherited = new Map<K, T>();
  for (const mapping of defaults) {
    const slot = key(mapping);
    if (explicit.has(slot)) continue;
    const previous = inherited.get(slot);
    if (previous !== undefined && !equivalent(previous, mapping)) {
      throw new TypeError(
        "Conflicting failure defaults. Supply an explicit operation mapping.",
      );
    }
    inherited.set(slot, mapping);
  }
  return [...local, ...inherited.values()];
}

export function appliesToWrite(
  mapping: DatabaseFailureState,
  kind: MutationState["kind"],
): boolean {
  if (kind === "delete") return mapping.kind === "referenced";
  return mapping.kind !== "referenced";
}
