/** Newline-delimited JSON: one message per line, UTF-8, `\n` terminated. */

export const DEFAULT_MAX_LINE_BYTES = 16 * 1024 * 1024;

export function encodeMessage(message: unknown): string {
  // JSON.stringify never emits a raw newline, so a message always stays on one line.
  return `${JSON.stringify(message)}\n`;
}

/** Splits a byte or text stream into lines. Feed chunks; get complete lines back. */
export class LineDecoder {
  private pending = "";
  private readonly decoder = new TextDecoder("utf-8");

  constructor(private readonly maxLineBytes: number = DEFAULT_MAX_LINE_BYTES) {}

  push(chunk: Uint8Array | string): string[] {
    this.pending += typeof chunk === "string" ? chunk : this.decoder.decode(chunk, { stream: true });
    const lines: string[] = [];
    let index = this.pending.indexOf("\n");
    while (index !== -1) {
      const line = this.pending.slice(0, index).replace(/\r$/, "");
      this.pending = this.pending.slice(index + 1);
      if (line.trim() !== "") lines.push(line);
      index = this.pending.indexOf("\n");
    }
    if (this.pending.length > this.maxLineBytes) {
      this.pending = "";
      throw new Error(`message exceeds ${this.maxLineBytes} bytes without a newline`);
    }
    return lines;
  }
}

/** Parses one line. Returns undefined for anything that is not a JSON object. */
export function parseLine(line: string): Record<string, unknown> | undefined {
  const parsed = parseLineStrict(line);
  return parsed.kind === "object" ? parsed.value : undefined;
}

/** Like `parseLine`, but tells a parse error apart from a valid JSON value that is not an object (an invalid request). */
export function parseLineStrict(
  line: string,
): { kind: "object"; value: Record<string, unknown> } | { kind: "invalid" } | { kind: "parse_error" } {
  let value: unknown;
  try {
    value = JSON.parse(line);
  } catch {
    return { kind: "parse_error" };
  }
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? { kind: "object", value: value as Record<string, unknown> }
    : { kind: "invalid" };
}
