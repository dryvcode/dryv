import { describe, expect, test } from "bun:test";
import { property, type StringFormatState } from "#/index";

describe("string formats", () => {
  test("canonical formats build formatted string properties", () => {
    expect(property.string.ip().toState()).toEqual(
      expect.objectContaining({ primitiveKind: "format", format: "ip" }),
    );
    expect(property.string.email().toState()).toEqual(
      expect.objectContaining({ primitiveKind: "format", format: "email" }),
    );
    expect(property.string.format("e164").toState()).toEqual(
      expect.objectContaining({ format: "e164" }),
    );
  });

  test("unknown formats are rejected with a pointer to patterns", () => {
    expect(() =>
      property.string.format("postcode" as StringFormatState),
    ).toThrow("use text with a pattern instead");
  });
});
