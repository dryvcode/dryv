import type { WorkflowValueSourceState } from "#/contracts/index";

export class WorkflowValueSource<T = unknown> {
  declare readonly __value?: T;
  readonly #resolve: () => WorkflowValueSourceState;

  constructor(resolve: () => WorkflowValueSourceState) {
    this.#resolve = resolve;
  }

  at(...path: readonly string[]): WorkflowValueSource<unknown> {
    return new WorkflowValueSource(() => {
      const value = this.toState();
      return { ...value, path: [...(value.path ?? []), ...path] };
    });
  }
  toState(): WorkflowValueSourceState {
    return this.#resolve();
  }
}
