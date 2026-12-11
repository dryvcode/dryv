import { describe, expect, test } from "bun:test";

import {
  satisfiesVersion,
  validateAuthorCompatibility,
} from "#/validation/compatibility";
import { encodeRecordForDigest, stableJson } from "#/protocol/encoding";
import { parseClientMessage } from "#/protocol/parsing";

describe("authoring protocol", () => {
  test("parses strict compile requests", () => {
    const request = parseClientMessage(
      JSON.stringify({
        type: "compile-request",
        session_id: "s",
        entrypoint: "authoring/app.ts",
        protocol_versions: ["dryv.authoring/v1alpha1"],
        runtime_ir_versions: ["dryv.ir/v1alpha1"],
        batch_size: 64,
      }),
    );
    expect(request.type).toBe("compile-request");
    expect(() =>
      parseClientMessage('{"type":"compile-request","extra":true}'),
    ).toThrow();
  });

  test("stable JSON preserves Unicode and sorts object keys", () => {
    expect(stableJson({ z: "✓", a: 1 })).toBe('{"a":1,"z":"✓"}');
  });

  test("semantic digest encoding excludes provenance", () => {
    const a = encodeRecordForDigest({
      kind: "info",
      value: { title: "T", version: "1" },
      source: { path: "a.ts", line: 1 },
    });
    const b = encodeRecordForDigest({
      kind: "info",
      value: { title: "T", version: "1" },
      source: { path: "b.ts", line: 99 },
    });
    expect(a).toBe(b);
  });

  test("author compatibility is representation-aware", () => {
    expect(satisfiesVersion("0.1.0", ">=0.1.0,<0.2")).toBe(true);
    expect(() =>
      validateAuthorCompatibility("0.1.0", "dryv.author.typescript/v0"),
    ).toThrow("representation");
    expect(() =>
      validateAuthorCompatibility("9.0.0", "dryv.author.typescript/v1alpha1"),
    ).toThrow("compatibility");
  });
});
