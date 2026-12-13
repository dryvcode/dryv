import { expect, test } from "bun:test";
import chalk from "chalk";

import { highlightLine } from "#root/src/cli/highlight.js";

const plain = (value: string): string =>
  // biome-ignore lint/suspicious/noControlCharactersInRegex: Strip ANSI colors.
  value.replace(/\u001B\[[0-9;]*m/g, "");

test("highlighting adds color without changing the text", () => {
  const previous = chalk.level;
  chalk.level = 1;
  try {
    for (const [line, file] of [
      ['{ "records": 28, "ok": true }', "a.json"],
      ['async def f(x: int = 50):  # "not a string"', "a.py"],
      ["const url = 'http://host'; // note", "a.ts"],
      ["SELECT id FROM t -- all", "a.sql"],
      ["key: value # note", "a.yaml"],
    ] as const) {
      const colored = highlightLine(line, file);
      expect(colored).not.toBe(line);
      expect(plain(colored)).toBe(line);
    }
    expect(highlightLine("return 1", "notes.txt")).toBe("return 1");
  } finally {
    chalk.level = previous;
  }
});
