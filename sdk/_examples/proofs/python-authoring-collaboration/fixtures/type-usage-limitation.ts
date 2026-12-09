import { TypeSpec } from "#repo/source/plugins/authoring/typescript/author/src/index";

// Value usage is not a pure type expression; this is an intentionally invalid baseline case.
new TypeSpec<string>({ kind: "primitive", name: "string" })
  .default("value")
  .toTypeState();
