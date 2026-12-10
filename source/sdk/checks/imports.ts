import { readFileSync, statSync } from "node:fs";
import { extname, resolve } from "node:path";
import ts from "typescript-parser";

const root = resolve(import.meta.dir, "../../..");
const files = Bun.spawnSync(
  ["git", "ls-files", "-co", "--exclude-standard", "-z"],
  { cwd: root },
);
if (files.exitCode !== 0) process.exit(files.exitCode);
let problems = 0;
for (const file of new Set(files.stdout.toString().split("\0"))) {
  if (/\.(?:j2|hbs|mustache|liquid|dart)$/.test(file)) {
    const path = resolve(root, file);
    if (!statSync(path, { throwIfNoEntry: false })?.isFile()) continue;
    const lines = readFileSync(path, "utf8").split("\n");
    for (const [index, line] of lines.entries()) {
      if (
        /(?:\bfrom\s+\.{2}|\b(?:from|import|export|require)\s*\(?\s*["'](?:\.\/)*\.\.\/)/.test(
          line,
        )
      ) {
        console.error(
          `${file}:${index + 1}: parent-relative template import. Use a package name or root alias.`,
        );
        problems++;
      }
    }
    continue;
  }
  if (![".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"].includes(extname(file)))
    continue;
  const path = resolve(root, file);
  if (!statSync(path, { throwIfNoEntry: false })?.isFile()) continue;
  const source = ts.createSourceFile(
    file,
    readFileSync(path, "utf8"),
    ts.ScriptTarget.Latest,
    true,
  );
  function visit(node: ts.Node): void {
    let specifier: ts.Node | undefined;
    if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node))
      specifier = node.moduleSpecifier;
    else if (ts.isImportTypeNode(node) && ts.isLiteralTypeNode(node.argument))
      specifier = node.argument.literal;
    else if (
      ts.isCallExpression(node) &&
      (node.expression.kind === ts.SyntaxKind.ImportKeyword ||
        (ts.isIdentifier(node.expression) &&
          node.expression.text === "require"))
    )
      specifier = node.arguments[0];
    if (
      specifier &&
      ts.isStringLiteralLike(specifier) &&
      specifier.text.split("/").includes("..")
    ) {
      const location = source.getLineAndCharacterOfPosition(
        specifier.getStart(source),
      );
      console.error(
        `${file}:${location.line + 1}:${location.character + 1}: parent-relative import ${JSON.stringify(specifier.text)}. Use a package name or root alias.`,
      );
      problems++;
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
}
console.log(`JS/TS imports checked, ${problems} violation(s).`);
const python = Bun.spawnSync(["python3", "source/sdk/checks/imports.py"], {
  cwd: root,
  stdout: "inherit",
  stderr: "inherit",
});
process.exit(problems || python.exitCode ? 1 : 0);
