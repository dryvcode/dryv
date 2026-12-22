import type { DurationState, RetryState } from "#/contracts/index";

export type DurationInput = DurationState | number;

function duration(value: DurationInput, field: string): DurationState {
  const secondsValue = typeof value === "number" ? value : value.seconds;
  if (!Number.isInteger(secondsValue) || secondsValue <= 0) {
    throw new TypeError(
      `${field} must be a positive integer number of seconds`,
    );
  }
  return { seconds: secondsValue };
}

export function seconds(value: number): DurationState {
  return duration(value, "seconds");
}

export function minutes(value: number): DurationState {
  return duration(value * 60, "minutes");
}

export function hours(value: number): DurationState {
  return duration(value * 3600, "hours");
}

export function resolveDuration(
  value: DurationInput,
  field: string,
): DurationState {
  return duration(value, field);
}

export interface RetryOptions {
  readonly maxAttempts: number;
  readonly backoff?: DurationInput;
  /** `exponential` doubles each delay; omission keeps every delay at `backoff`. */
  readonly growth?: "fixed" | "exponential";
  /** The longest delay between two attempts. Needs `backoff`. */
  readonly ceiling?: DurationInput;
  /** Whether a timeout bounds each attempt or the whole call. */
  readonly deadline?: "attempt" | "call";
}

export function resolveRetry(options: RetryOptions): RetryState {
  if (!Number.isInteger(options.maxAttempts) || options.maxAttempts < 1) {
    throw new TypeError("retry maxAttempts must be >= 1");
  }
  if (options.growth !== undefined || options.ceiling !== undefined) {
    if (options.backoff === undefined)
      throw new TypeError("retry growth and ceiling need a backoff");
  }
  return {
    maxAttempts: options.maxAttempts,
    ...(options.backoff === undefined
      ? {}
      : { backoff: resolveDuration(options.backoff, "retry backoff") }),
    ...(options.growth === undefined ? {} : { growth: options.growth }),
    ...(options.ceiling === undefined
      ? {}
      : { ceiling: resolveDuration(options.ceiling, "retry ceiling") }),
    ...(options.deadline === undefined ? {} : { deadline: options.deadline }),
  };
}
