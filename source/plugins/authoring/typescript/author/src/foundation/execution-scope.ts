import {
  type DurationInput,
  resolveDuration,
  resolveRetry,
} from "#/behavior/duration";
import type { DurationState, RetryState } from "#/contracts/index";
import { Declaration } from "#/foundation/declaration";

/** These author defaults are resolved onto operations before emitting Runtime IR. */
export abstract class ExecutionScope<
  K extends "application" | "group" | "feature",
> extends Declaration<K> {
  private _timeout?: DurationState;
  private _retry?: RetryState;

  timeout(value: DurationInput): this {
    this._timeout = resolveDuration(value, "operation timeout");
    return this;
  }

  retry(options: {
    readonly maxAttempts: number;
    readonly backoff?: DurationInput;
  }): this {
    this._retry = resolveRetry(options);
    return this;
  }

  protected executionDefaults() {
    return {
      ...(this._timeout === undefined ? {} : { timeout: this._timeout }),
      ...(this._retry === undefined ? {} : { retry: this._retry }),
    };
  }
}
