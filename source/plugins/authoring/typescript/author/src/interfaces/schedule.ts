import type { ScheduleFacetState, ScheduleState } from "#/contracts/index";
import { type DurationInput, seconds } from "#/behavior/duration";
import { requireText } from "#/foundation/metadata";
import type { FacetDeclaration } from "#/interfaces/facet";

export function interval(every: DurationInput): ScheduleState {
  return {
    kind: "interval",
    every: typeof every === "number" ? seconds(every) : every,
  };
}

export function daily(
  hour: number,
  minute = 0,
  timezone = "UTC",
): ScheduleState {
  if (!Number.isInteger(hour) || hour < 0 || hour > 23) {
    throw new TypeError("daily schedule hour must be 0-23");
  }
  if (!Number.isInteger(minute) || minute < 0 || minute > 59) {
    throw new TypeError("daily schedule minute must be 0-59");
  }
  return {
    kind: "daily",
    hour,
    minute,
    timezone: requireText(timezone, "schedule timezone"),
  };
}

export class ScheduleFacetDeclaration implements FacetDeclaration {
  readonly #schedule: ScheduleState;
  private _description?: string;

  constructor(scheduleValue: ScheduleState) {
    this.#schedule = scheduleValue;
  }

  description(value: string): this {
    this._description = requireText(value, "schedule facet description");
    return this;
  }

  toState(): ScheduleFacetState {
    return {
      kind: "schedule",
      ...(this._description === undefined
        ? {}
        : { description: this._description }),
      schedule: this.#schedule,
    };
  }
}

export function schedule(
  scheduleValue: ScheduleState,
): ScheduleFacetDeclaration {
  return new ScheduleFacetDeclaration(scheduleValue);
}
