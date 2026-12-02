import type { TypeParameterState } from "#/contracts/index";

export class TypeParameter<const N extends string = string> {
  readonly name: N;
  readonly description?: string;

  constructor(name: N, description?: string) {
    if (!name.trim()) {
      throw new TypeError("type parameter name must not be empty");
    }
    this.name = name;
    if (description !== undefined) this.description = description;
  }

  toState(): TypeParameterState {
    return {
      name: this.name,
      ...(this.description === undefined
        ? {}
        : { description: this.description }),
    };
  }
}

export function typeParameter<const N extends string>(
  name: N,
  description?: string,
): TypeParameter<N> {
  return new TypeParameter(name, description);
}
