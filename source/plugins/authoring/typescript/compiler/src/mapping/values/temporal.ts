import type {
  DeclarationRef,
  TemporalBoundState,
  TemporalDirectionRuleState,
  TemporalDurationState,
  TemporalKindState,
  TemporalPrecisionState,
  TemporalPropertyState,
  TemporalValueState,
} from "@dryvcode/author";
import { CompilerError, ErrorCode, requirePresent } from "#/errors";
import type { RegistryIndex } from "#/mapping/context/resolver";
import type { JsonObject, JsonValue } from "#/protocol/contracts";

type ComponentKind = Exclude<TemporalKindState, "duration" | "interval">;

interface DateTimeComponents {
  readonly year: number;
  readonly month: number;
  readonly day: number;
  readonly hour: number;
  readonly minute: number;
  readonly second: number;
  readonly micros: number;
}

const durationKeys = [
  "years",
  "months",
  "days",
  "hours",
  "minutes",
  "seconds",
  "milliseconds",
] as const;

function invalid(message: string): never {
  throw new CompilerError(ErrorCode.REPRESENTATION_INVALID, message);
}

function requireInteger(
  value: number | undefined,
  name: string,
  min: number,
  max: number,
  fallback?: number,
): number {
  if (value === undefined) {
    if (fallback !== undefined) return fallback;
    return invalid(`temporal ${name} is required`);
  }
  if (!Number.isInteger(value) || value < min || value > max) {
    return invalid(
      `temporal ${name} must be an integer between ${min} and ${max}`,
    );
  }
  return value;
}

function pad(value: number, width = 2): string {
  return String(value).padStart(width, "0");
}

function fractionMicros(value: TemporalValueState): number {
  if (value.millisecond !== undefined && value.microsecond !== undefined) {
    invalid("temporal values cannot define both millisecond and microsecond");
  }
  if (value.microsecond !== undefined) {
    return requireInteger(value.microsecond, "microsecond", 0, 999_999);
  }
  return requireInteger(value.millisecond, "millisecond", 0, 999, 0) * 1000;
}

function utcMilliseconds(value: DateTimeComponents): number {
  const result = new Date(0);
  result.setUTCFullYear(value.year, value.month - 1, value.day);
  result.setUTCHours(
    value.hour,
    value.minute,
    value.second,
    Math.floor(value.micros / 1000),
  );
  return result.getTime();
}

function validateCalendarDate(year: number, month: number, day: number): void {
  const probe = new Date(0);
  probe.setUTCFullYear(year, month - 1, day);
  probe.setUTCHours(0, 0, 0, 0);
  if (
    probe.getUTCFullYear() !== year ||
    probe.getUTCMonth() !== month - 1 ||
    probe.getUTCDate() !== day
  ) {
    invalid("temporal date components do not form a valid calendar date");
  }
}

function dateTimeComponents(value: TemporalValueState): DateTimeComponents {
  const year = requireInteger(value.year, "year", 1, 9999);
  const month = requireInteger(value.month, "month", 1, 12);
  const day = requireInteger(value.day, "day", 1, 31);
  const hour = requireInteger(value.hour, "hour", 0, 23, 0);
  const minute = requireInteger(value.minute, "minute", 0, 59, 0);
  const second = requireInteger(value.second, "second", 0, 59, 0);
  const micros = fractionMicros(value);
  validateCalendarDate(year, month, day);
  return { year, month, day, hour, minute, second, micros };
}

function fractionText(
  micros: number,
  precision?: TemporalPrecisionState,
): string {
  if (precision === "second") {
    if (micros !== 0) {
      invalid(
        "second precision temporal values cannot include fractional seconds",
      );
    }
    return "";
  }
  if (precision === "millisecond") {
    if (micros % 1000 !== 0) {
      invalid(
        "millisecond precision cannot represent authored microseconds exactly",
      );
    }
    return `.${pad(micros / 1000, 3)}`;
  }
  if (precision === "microsecond") {
    return `.${pad(micros, 6)}`;
  }
  if (micros === 0) return "";
  return `.${pad(micros, 6).replace(/0+$/, "")}`;
}

function localDateTime(
  value: DateTimeComponents,
  precision?: TemporalPrecisionState,
): string {
  const date = `${pad(value.year, 4)}-${pad(value.month)}-${pad(value.day)}`;
  const time = `${pad(value.hour)}:${pad(value.minute)}:${pad(value.second)}`;
  return `${date}T${time}${fractionText(value.micros, precision)}`;
}

function canonicalDate(value: TemporalValueState): string {
  if (
    value.hour !== undefined ||
    value.minute !== undefined ||
    value.second !== undefined ||
    value.millisecond !== undefined ||
    value.microsecond !== undefined
  ) {
    invalid("date bounds cannot include time components");
  }
  const year = requireInteger(value.year, "year", 1, 9999);
  const month = requireInteger(value.month, "month", 1, 12);
  const day = requireInteger(value.day, "day", 1, 31);
  validateCalendarDate(year, month, day);
  return `${pad(year, 4)}-${pad(month)}-${pad(day)}`;
}

function canonicalYearMonth(value: TemporalValueState): string {
  if (
    value.day !== undefined ||
    value.hour !== undefined ||
    value.minute !== undefined ||
    value.second !== undefined ||
    value.millisecond !== undefined ||
    value.microsecond !== undefined
  ) {
    invalid("year-month bounds may only define year and month");
  }
  const year = requireInteger(value.year, "year", 1, 9999);
  const month = requireInteger(value.month, "month", 1, 12);
  return `${pad(year, 4)}-${pad(month)}`;
}

function canonicalMonthDay(value: TemporalValueState): string {
  if (
    value.year !== undefined ||
    value.hour !== undefined ||
    value.minute !== undefined ||
    value.second !== undefined ||
    value.millisecond !== undefined ||
    value.microsecond !== undefined
  ) {
    invalid("month-day bounds may only define month and day");
  }
  const month = requireInteger(value.month, "month", 1, 12);
  const day = requireInteger(value.day, "day", 1, 31);
  validateCalendarDate(2000, month, day);
  return `--${pad(month)}-${pad(day)}`;
}

function canonicalTime(value: TemporalValueState): string {
  if (
    value.year !== undefined ||
    value.month !== undefined ||
    value.day !== undefined
  ) {
    invalid("time bounds cannot include date components");
  }
  const hour = requireInteger(value.hour, "hour", 0, 23);
  const minute = requireInteger(value.minute, "minute", 0, 59, 0);
  const second = requireInteger(value.second, "second", 0, 59, 0);
  const micros = fractionMicros(value);
  return `${pad(hour)}:${pad(minute)}:${pad(second)}${fractionText(micros)}`;
}

function timeZoneFormatter(timeZone: string): Intl.DateTimeFormat {
  try {
    return new Intl.DateTimeFormat("en-CA", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    });
  } catch {
    return invalid(`invalid IANA time zone ${JSON.stringify(timeZone)}`);
  }
}

function assertTimeZone(timeZone: string): void {
  timeZoneFormatter(timeZone);
}

function partsAt(
  instantMilliseconds: number,
  timeZone: string,
): Omit<DateTimeComponents, "micros"> {
  const values = new Map<string, string>();
  const formatter = timeZoneFormatter(timeZone);
  for (const part of formatter.formatToParts(new Date(instantMilliseconds))) {
    if (part.type !== "literal") values.set(part.type, part.value);
  }
  const read = (name: string): number => {
    const raw = values.get(name);
    if (raw === undefined) {
      return invalid(`time zone formatter omitted ${name}`);
    }
    return Number(raw);
  };
  return {
    year: read("year"),
    month: read("month"),
    day: read("day"),
    hour: read("hour"),
    minute: read("minute"),
    second: read("second"),
  };
}

function positiveModulo(value: number, divisor: number): number {
  return ((value % divisor) + divisor) % divisor;
}

function offsetMinutesAt(
  instantMilliseconds: number,
  timeZone: string,
): number {
  const remainder = positiveModulo(instantMilliseconds, 1000);
  const wholeSecond = instantMilliseconds - remainder;
  const parts = partsAt(wholeSecond, timeZone);
  const representedAsUtc = utcMilliseconds({
    ...parts,
    micros: 0,
  });
  const minutes = (representedAsUtc - wholeSecond) / 60_000;
  if (!Number.isInteger(minutes)) {
    invalid(
      `time zone ${JSON.stringify(timeZone)} has a historical sub-minute offset that cannot be represented canonically`,
    );
  }
  return minutes;
}

function sameLocalTime(
  instantMilliseconds: number,
  timeZone: string,
  expected: DateTimeComponents,
): boolean {
  const parts = partsAt(instantMilliseconds, timeZone);
  return (
    parts.year === expected.year &&
    parts.month === expected.month &&
    parts.day === expected.day &&
    parts.hour === expected.hour &&
    parts.minute === expected.minute &&
    parts.second === expected.second &&
    positiveModulo(instantMilliseconds, 1000) ===
      Math.floor(expected.micros / 1000)
  );
}

function resolveLocalInstant(
  value: DateTimeComponents,
  timeZone: string,
): { readonly instant: number; readonly offsetMinutes: number } {
  assertTimeZone(timeZone);
  const localAsUtc = utcMilliseconds(value);
  const offsets = new Set<number>();
  for (const hours of [-48, -24, -12, 0, 12, 24, 48]) {
    offsets.add(offsetMinutesAt(localAsUtc + hours * 3_600_000, timeZone));
  }
  const candidates = [...offsets]
    .map((offsetMinutes) => ({
      instant: localAsUtc - offsetMinutes * 60_000,
      offsetMinutes,
    }))
    .filter((candidate) => sameLocalTime(candidate.instant, timeZone, value));

  const local = localDateTime(value);
  const zone = JSON.stringify(timeZone);
  if (candidates.length === 0) {
    invalid(`local date-time ${local} does not exist in time zone ${zone}`);
  }
  if (candidates.length > 1) {
    invalid(
      `local date-time ${local} is ambiguous in time zone ${zone}; author an unambiguous instant`,
    );
  }
  return requirePresent(candidates[0], "temporal candidate");
}

function instantDateTime(
  instantMilliseconds: number,
  micros: number,
  precision: TemporalPrecisionState,
): string {
  const instant = new Date(instantMilliseconds);
  const base = `${pad(instant.getUTCFullYear(), 4)}-${pad(
    instant.getUTCMonth() + 1,
  )}-${pad(instant.getUTCDate())}T${pad(instant.getUTCHours())}:${pad(
    instant.getUTCMinutes(),
  )}:${pad(instant.getUTCSeconds())}`;
  return `${base}${fractionText(micros, precision)}Z`;
}

function canonicalInstant(
  value: TemporalValueState,
  precision: TemporalPrecisionState,
  inheritedTimeZone?: string,
): string {
  const components = dateTimeComponents(value);
  const timeZone = value.timeZone ?? inheritedTimeZone ?? "UTC";
  const { instant } = resolveLocalInstant(components, timeZone);
  return instantDateTime(instant, components.micros, precision);
}

function offsetText(minutes: number): string {
  const sign = minutes < 0 ? "-" : "+";
  const absolute = Math.abs(minutes);
  return `${sign}${pad(Math.floor(absolute / 60))}:${pad(absolute % 60)}`;
}

function canonicalZonedDateTime(
  value: TemporalValueState,
  precision: TemporalPrecisionState,
  inheritedTimeZone?: string,
): string {
  const components = dateTimeComponents(value);
  const timeZone = value.timeZone ?? inheritedTimeZone;
  if (timeZone === undefined) {
    invalid("zoned date-time bounds require an IANA time zone");
  }
  const { offsetMinutes } = resolveLocalInstant(components, timeZone);
  const local = localDateTime(components, precision);
  return `${local}${offsetText(offsetMinutes)}[${timeZone}]`;
}

function isExpressionRef(
  value: TemporalBoundState,
): value is DeclarationRef<"expression"> {
  return (
    typeof value === "object" &&
    value !== null &&
    "kind" in value &&
    value.kind === "expression" &&
    "identity" in value &&
    typeof value.identity === "symbol"
  );
}

function isDurationState(value: object): value is TemporalDurationState {
  return durationKeys.some(
    (key) => typeof (value as TemporalDurationState)[key] === "number",
  );
}

function compileStaticTemporalValue(
  value: TemporalValueState,
  kind: ComponentKind,
  precision: TemporalPrecisionState | undefined,
  inheritedTimeZone?: string,
): string {
  if (value.timeZone !== undefined) assertTimeZone(value.timeZone);
  if (
    value.timeZone !== undefined &&
    kind !== "instant" &&
    kind !== "zoned-date-time"
  ) {
    invalid(`absolute ${kind} bounds cannot define a bound-specific time zone`);
  }

  switch (kind) {
    case "date":
      return canonicalDate(value);
    case "time":
      return canonicalTime(value);
    case "date-time":
      return localDateTime(dateTimeComponents(value));
    case "instant":
      if (precision === undefined) invalid("instant requires precision");
      return canonicalInstant(value, precision, inheritedTimeZone);
    case "zoned-date-time":
      if (precision === undefined)
        invalid("zoned-date-time requires precision");
      return canonicalZonedDateTime(value, precision, inheritedTimeZone);
    case "year-month":
      return canonicalYearMonth(value);
    case "month-day":
      return canonicalMonthDay(value);
  }
}

function compileDurationObject(value: TemporalDurationState): JsonObject {
  const result: Record<string, JsonValue> = {};
  let positive = false;
  for (const key of durationKeys) {
    const item = value[key];
    if (item === undefined) continue;
    if (!Number.isInteger(item) || item < 0) {
      invalid(`temporal duration ${key} must be a non-negative integer`);
    }
    if (item > 0) positive = true;
    result[key] = item;
  }
  if (!positive) {
    invalid("temporal duration requires at least one positive unit");
  }
  return result;
}

function fixedDurationText(value: TemporalDurationState): string {
  if (value.years !== undefined || value.months !== undefined) {
    invalid(
      "duration/interval range bounds cannot use calendar-dependent years or months",
    );
  }
  compileDurationObject(value);
  const days = value.days ?? 0;
  const hours = value.hours ?? 0;
  const minutes = value.minutes ?? 0;
  const milliseconds = value.milliseconds ?? 0;
  const seconds = value.seconds ?? 0;
  const secondValue = seconds + milliseconds / 1000;
  let result = "P";
  if (days > 0) result += `${days}D`;
  if (hours > 0 || minutes > 0 || secondValue > 0) {
    result += "T";
    if (hours > 0) result += `${hours}H`;
    if (minutes > 0) result += `${minutes}M`;
    if (secondValue > 0) {
      const text = Number.isInteger(secondValue)
        ? String(secondValue)
        : secondValue.toFixed(3).replace(/0+$/, "");
      result += `${text}S`;
    }
  }
  if (result === "P") invalid("fixed duration range bound cannot be zero");
  return result;
}

function compileRangeBound(
  value: TemporalBoundState,
  state: TemporalPropertyState,
  resolver: RegistryIndex,
): JsonValue {
  if (typeof value === "string") return value;
  if (isExpressionRef(value)) {
    return { $ref: resolver.pointer(value, "expression") };
  }
  if (state.temporalKind === "duration" || state.temporalKind === "interval") {
    if (!isDurationState(value)) {
      invalid(
        `${state.temporalKind} range bounds must be fixed durations or expression refs`,
      );
    }
    return fixedDurationText(value);
  }
  if (isDurationState(value)) {
    invalid(
      `temporal kind ${JSON.stringify(state.temporalKind)} does not accept a duration range bound`,
    );
  }
  return compileStaticTemporalValue(
    value,
    state.temporalKind,
    state.precision,
    state.timeZone,
  );
}

function compileDirectionRule(value: TemporalDirectionRuleState): JsonValue {
  return value === true ? true : compileDurationObject(value);
}

export function compileTemporalProperty(
  value: TemporalPropertyState,
  resolver: RegistryIndex,
): JsonObject {
  const result: Record<string, JsonValue> = { kind: value.temporalKind };
  if (value.precision !== undefined) result.precision = value.precision;
  if (value.point !== undefined) {
    result.point = { $ref: resolver.pointer(value.point, "temporal") };
  }
  if (value.timeZone !== undefined) {
    assertTimeZone(value.timeZone);
    result.time_zone = value.timeZone;
  }
  if (value.range !== undefined) {
    const range: Record<string, JsonValue> = {};
    if (value.range.min !== undefined) {
      range.min = compileRangeBound(value.range.min, value, resolver);
    }
    if (value.range.max !== undefined) {
      range.max = compileRangeBound(value.range.max, value, resolver);
    }
    result.range = range;
  }
  if (value.past !== undefined) {
    result.past = compileDirectionRule(value.past);
  }
  if (value.future !== undefined) {
    result.future = compileDirectionRule(value.future);
  }
  return result;
}
