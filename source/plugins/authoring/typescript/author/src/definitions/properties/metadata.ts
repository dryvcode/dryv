import type { CanonicalValue } from "#/contracts/index";

export interface DefinitionMetadata {
  readonly examples: readonly CanonicalValue[];
}

export function definitionMetadata(
  examples: readonly CanonicalValue[],
): DefinitionMetadata {
  return { examples: [...examples] };
}
