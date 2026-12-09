/** Discover exports and namespace members with the TypeScript compiler, including generics. */
import ts from "typescript-parser";
import path from "node:path";

const root = path.resolve(
  import.meta.dir,
  "../../../../../../../source/plugins/authoring/typescript/author",
);
const loaded = ts.readConfigFile(
  path.join(root, "tsconfig.json"),
  ts.sys.readFile,
);
if (loaded.error)
  throw new Error(
    ts.flattenDiagnosticMessageText(loaded.error.messageText, "\n"),
  );
const config = ts.parseJsonConfigFileContent(loaded.config, ts.sys, root);
const index = path.join(root, "src/index.ts");
const program = ts.createProgram([index], { ...config.options, noEmit: true });
const checker = program.getTypeChecker();
const source = program.getSourceFile(index);
if (!source) throw new Error("Author index is missing");
const module = checker.getSymbolAtLocation(source);
if (!module) throw new Error("Author index has no module symbol");
const result = new Map<string, { name: string; source: string }>();
const origin = (symbol: ts.Symbol): ts.Declaration | undefined =>
  symbol
    .getDeclarations()
    ?.find((node) =>
      node.getSourceFile().fileName.startsWith(path.join(root, "src")),
    );
function visit(
  name: string,
  symbol: ts.Symbol,
  seen: ReadonlySet<ts.Type>,
): void {
  const target =
    symbol.flags & ts.SymbolFlags.Alias
      ? checker.getAliasedSymbol(symbol)
      : symbol;
  const declaration = origin(target);
  if (!declaration) return;
  result.set(name, {
    name: `typescript:${name}`,
    source: path.relative(
      path.join(root, "src"),
      declaration.getSourceFile().fileName,
    ),
  });
  if (ts.isClassDeclaration(declaration)) {
    for (const member of declaration.members) {
      if (
        !ts.isMethodDeclaration(member) ||
        !member.name ||
        !ts.isIdentifier(member.name)
      )
        continue;
      if (
        member.modifiers?.some(
          (modifier) =>
            modifier.kind === ts.SyntaxKind.PrivateKeyword ||
            modifier.kind === ts.SyntaxKind.ProtectedKeyword,
        )
      )
        continue;
      const method = checker.getSymbolAtLocation(member.name);
      if (method) visit(`${name}.${member.name.text}`, method, seen);
    }
    return;
  }
  if (!(target.flags & ts.SymbolFlags.Value)) return;
  const type = checker.getTypeOfSymbolAtLocation(target, declaration);
  if (seen.has(type)) return;
  const next = new Set(seen).add(type);
  for (const member of checker.getPropertiesOfType(type)) {
    if (
      !origin(member) ||
      member.name.startsWith("_") ||
      member.name === "prototype"
    )
      continue;
    visit(`${name}.${member.name}`, member, next);
  }
}
for (const exported of checker.getExportsOfModule(module))
  visit(exported.name, exported, new Set());
console.log(
  JSON.stringify(
    [...result.values()].sort((a, b) => a.name.localeCompare(b.name)),
  ),
);
