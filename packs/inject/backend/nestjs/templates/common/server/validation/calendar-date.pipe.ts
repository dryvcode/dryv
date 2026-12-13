import {
  BadRequestException,
  Injectable,
  type PipeTransform,
} from "@nestjs/common";
/** Calendar dates stay YYYY-MM-DD strings; timezone conversion must never move the day. */
@Injectable()
export class CalendarDatePipe implements PipeTransform<unknown, string> {
  transform(value: unknown): string {
    if (
      typeof value !== "string" ||
      !/^\d{4}-\d{2}-\d{2}$/.test(value) ||
      !Number.isFinite(Date.parse(value)) ||
      new Date(value).toISOString().slice(0, 10) !== value
    )
      throw new BadRequestException(
        "Expected a valid YYYY-MM-DD calendar date",
      );
    return value;
  }
}
