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

export function resolveRetry(options: {
  readonly maxAttempts: number;
  readonly backoff?: DurationInput;
}): RetryState {
  if (!Number.isInteger(options.maxAttempts) || options.maxAttempts < 1) {
    throw new TypeError("retry maxAttempts must be >= 1");
  }
  return {
    maxAttempts: options.maxAttempts,
    ...(options.backoff === undefined
      ? {}
      : { backoff: resolveDuration(options.backoff, "retry backoff") }),
  };
}
