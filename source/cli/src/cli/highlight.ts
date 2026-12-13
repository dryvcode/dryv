/** Small line-based syntax highlighter for diffs and previews. It only adds color, never changes text. */
import chalk from "chalk";

const KEYWORDS: Record<string, string> = {
  ts: "abstract|as|async|await|break|case|catch|class|const|continue|default|else|enum|export|extends|false|finally|for|from|function|if|implements|import|in|interface|let|new|null|of|private|protected|public|readonly|return|static|super|switch|this|throw|true|try|type|typeof|undefined|var|void|while",
  py: "and|as|assert|async|await|break|class|continue|def|del|elif|else|except|False|finally|for|from|global|if|import|in|is|lambda|None|nonlocal|not|or|pass|raise|return|True|try|while|with|yield",
  sql: "add|all|alter|and|as|asc|by|cascade|check|column|constraint|create|default|delete|desc|distinct|drop|exists|foreign|from|group|having|if|in|index|insert|into|is|join|key|left|limit|not|null|on|or|order|primary|references|select|set|table|unique|update|values|view|where",
  data: "true|false|null",
};

const LANGUAGES: Record<string, string> = {
  ts: "ts",
  tsx: "ts",
  js: "ts",
  jsx: "ts",
  dart: "ts",
  java: "ts",
  go: "ts",
  rs: "ts",
  py: "py",
  sql: "sql",
  json: "data",
  jsonl: "data",
  yaml: "data",
  yml: "data",
};

export function highlightLine(line: string, file: string): string {
  const language =
    LANGUAGES[file.slice(file.lastIndexOf(".") + 1).toLowerCase()];
  if (language === undefined) return line;
  const comment =
    language === "py" || /\.ya?ml$/i.test(file)
      ? "#.*$"
      : language === "sql"
        ? "--.*$"
        : language === "ts"
          ? "\\/\\/.*$"
          : "(?!)";
  const token = new RegExp(
    [
      `(?<string>"(?:\\\\.|[^"\\\\])*"|'(?:\\\\.|[^'\\\\])*'|\`(?:\\\\.|[^\`\\\\])*\`)`,
      `(?<comment>${comment})`,
      `(?<keyword>\\b(?:${KEYWORDS[language]})\\b)`,
      "(?<number>\\b\\d+(?:\\.\\d+)?\\b)",
      "(?<key>^\\s*(?:- )?[A-Za-z_][\\w.-]*(?=:))",
    ].join("|"),
    language === "sql" ? "gi" : "g",
  );
  return line.replace(token, (...args) => {
    const match = args[0] as string;
    const groups = args[args.length - 1] as Record<string, string | undefined>;
    if (groups.comment !== undefined) return chalk.dim(match);
    if (groups.string !== undefined) {
      const rest = (args[args.length - 2] as string).slice(
        (args[args.length - 3] as number) + match.length,
      );
      return language === "data" && /^\s*:/.test(rest)
        ? chalk.cyan(match)
        : chalk.green(match);
    }
    if (groups.keyword !== undefined) return chalk.magenta(match);
    if (groups.number !== undefined) return chalk.yellow(match);
    return language === "data" ? chalk.cyan(match) : match;
  });
}

export function highlight(text: string, file: string): string {
  return text
    .split("\n")
    .map((line) => highlightLine(line, file))
    .join("\n");
}
