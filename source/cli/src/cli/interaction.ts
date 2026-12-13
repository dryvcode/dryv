import path from "node:path";
import { createInterface } from "node:readline/promises";

export interface InteractionOptions {
  readonly input: boolean;
  readonly yes: boolean;
  readonly json: boolean;
  readonly quiet: boolean;
  readonly stdinTTY?: boolean;
  readonly stdoutTTY?: boolean;
  readonly ci?: boolean;
}

export interface Choice<T extends string> {
  readonly value: T;
  readonly label: string;
  readonly description?: string;
}

export interface PromptIO {
  readonly writeLine: (message: string) => void;
  readonly question: (message: string) => Promise<string>;
  readonly close: () => void;
}

export class PromptCancelled extends Error {
  constructor(message = "prompt cancelled") {
    super(message);
    this.name = "PromptCancelled";
  }
}

export class InputRequired extends Error {
  constructor(message = "input required") {
    super(message);
    this.name = "InputRequired";
  }
}

export class InteractionPolicy {
  constructor(readonly options: InteractionOptions) {}

  get canPrompt(): boolean {
    return (
      this.options.input &&
      !this.options.yes &&
      !this.options.json &&
      !this.options.quiet &&
      !this.options.ci &&
      this.options.stdinTTY === true &&
      this.options.stdoutTTY === true &&
      !process.argv.includes("--plain")
    );
  }

  requirePrompt(message: string): void {
    if (!this.canPrompt) throw new InputRequired(message);
  }
}

export function defaultInteractionPolicy(
  options: Partial<InteractionOptions> = {},
): InteractionPolicy {
  return new InteractionPolicy({
    input: options.input ?? true,
    yes: options.yes ?? false,
    json: options.json ?? false,
    quiet: options.quiet ?? false,
    stdinTTY: options.stdinTTY ?? process.stdin.isTTY,
    stdoutTTY: options.stdoutTTY ?? process.stdout.isTTY,
    ci: options.ci ?? process.env.CI !== undefined,
  });
}

function consolePrompt(): PromptIO {
  const prompt = createInterface({
    input: process.stdin,
    output: process.stdout,
  });
  return {
    writeLine: (message) => console.log(message),
    question: (message) => prompt.question(message),
    close: () => prompt.close(),
  };
}

function consoleSecretPrompt(): PromptIO {
  const prompt = createInterface({
    input: process.stdin,
    output: process.stdout,
  });
  return {
    writeLine: (message) => console.log(message),
    question: (message) =>
      new Promise<string>((resolveAnswer) => {
        process.stdout.write(message);
        const stdin = process.stdin;
        const wasRaw = stdin.isRaw === true;
        stdin.setRawMode?.(true);
        let value = "";
        const onData = (chunk: Buffer | string): void => {
          for (const char of String(chunk)) {
            if (char === "\r" || char === "\n") {
              process.stdout.write("\n");
              stdin.off("data", onData);
              stdin.setRawMode?.(wasRaw);
              resolveAnswer(value);
              return;
            }
            if (char === "\u0003") {
              stdin.off("data", onData);
              stdin.setRawMode?.(wasRaw);
              resolveAnswer("");
              return;
            }
            if (char === "\u007f" || char === "\b") value = value.slice(0, -1);
            else if (char >= " ") value += char;
          }
        };
        stdin.on("data", onData);
        stdin.resume();
      }),
    close: () => prompt.close(),
  };
}

async function withPrompt<T>(
  unavailableMessage: string,
  policy: InteractionPolicy,
  run: (prompt: PromptIO) => Promise<T>,
  promptFactory: () => PromptIO = consolePrompt,
): Promise<T> {
  policy.requirePrompt(unavailableMessage);
  const prompt = promptFactory();
  try {
    return await run(prompt);
  } catch (error: unknown) {
    if (error instanceof PromptCancelled) throw error;
    if (
      error instanceof Error &&
      (error.name === "AbortError" ||
        error.message === "The operation was aborted")
    ) {
      throw new PromptCancelled("prompt cancelled");
    }
    throw new PromptCancelled(
      error instanceof Error ? error.message : "prompt cancelled",
    );
  } finally {
    prompt.close();
  }
}

function renderChoices<T extends string>(
  prompt: PromptIO,
  choices: readonly Choice<T>[],
): void {
  choices.forEach((choice, index) => {
    const description =
      choice.description === undefined ? "" : ` - ${choice.description}`;
    prompt.writeLine(`  ${index + 1}. ${choice.label}${description}`);
  });
}

function requireChoices<T extends string>(
  choices: readonly Choice<T>[],
  message: string,
): void {
  if (choices.length === 0) throw new InputRequired(message);
}

export function parseChoice<T extends string>(
  answer: string,
  choices: readonly Choice<T>[],
): T {
  const trimmed = answer.trim();
  if (trimmed === "") throw new PromptCancelled();
  const index = Number.parseInt(trimmed, 10);
  if (
    Number.isInteger(index) &&
    String(index) === trimmed &&
    index >= 1 &&
    index <= choices.length
  ) {
    const choice = choices[index - 1];
    if (choice) return choice.value;
  }
  const exact = choices.find((choice) => choice.value === trimmed);
  if (exact !== undefined) return exact.value;
  throw new PromptCancelled(`unknown selection: ${trimmed}`);
}

export function parseMultiChoice<T extends string>(
  answer: string,
  choices: readonly Choice<T>[],
): readonly T[] {
  const trimmed = answer.trim();
  if (trimmed === "") return Object.freeze([]);
  const result: T[] = [];
  const seen = new Set<T>();
  for (const token of trimmed
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item !== "")) {
    const value = parseChoice(token, choices);
    if (!seen.has(value)) {
      seen.add(value);
      result.push(value);
    }
  }
  return Object.freeze(result);
}

export function searchChoices<T extends string>(
  query: string,
  choices: readonly Choice<T>[],
): readonly Choice<T>[] {
  const normalized = query.trim().toLowerCase();
  if (normalized === "") return choices;
  const terms = normalized.split(/\s+/);
  return Object.freeze(
    choices.filter((choice) => {
      const haystack =
        `${choice.value} ${choice.label} ${choice.description ?? ""}`.toLowerCase();
      return terms.every((term) => haystack.includes(term));
    }),
  );
}

export function validateTextInput(value: string, fieldName = "value"): string {
  const trimmed = value.trim();
  if (trimmed === "") throw new PromptCancelled(`${fieldName} is required`);
  return trimmed;
}

export function validatePathInput(
  value: string,
  options: { readonly portable?: boolean } = {},
): string {
  const trimmed = validateTextInput(value, "path");
  if (options.portable === true) {
    if (
      path.isAbsolute(trimmed) ||
      trimmed.includes("\\") ||
      trimmed.split("/").includes("..")
    ) {
      throw new PromptCancelled("path must be portable");
    }
  }
  return trimmed;
}

/** Read one keypress. Ctrl+C and Escape reject as cancelled. */
export function readKey(
  stdin: NodeJS.ReadStream = process.stdin,
): Promise<string> {
  return new Promise((resolve, reject) => {
    const wasRaw = stdin.isRaw === true;
    stdin.setRawMode?.(true);
    stdin.resume();
    stdin.once("data", (chunk: Buffer | string) => {
      stdin.setRawMode?.(wasRaw);
      stdin.pause();
      const key = String(chunk);
      if (key === "\u0003" || key === "\u001B") reject(new PromptCancelled());
      else resolve(key === "\r" || key === "\n" ? "enter" : key.toLowerCase());
    });
  });
}

/**
 * `[y]es [n]o [d]iff` on one keypress. Enter takes `fallback`; `d` calls `showDiff` and asks again.
 */
export async function applyPrompt(
  question: string,
  policy: InteractionPolicy,
  fallback: boolean,
  showDiff: (() => void) | null,
  key: () => Promise<string> = readKey,
  write: (text: string) => void = (text) => void process.stdout.write(text),
): Promise<boolean> {
  policy.requirePrompt("confirmation requires an interactive terminal");
  const options = `${fallback ? "[Y]es [n]o" : "[y]es [N]o"}${showDiff ? " [d]iff" : ""}`;
  while (true) {
    write(`${question} ${options} › `);
    let answer: string;
    try {
      answer = await key();
    } catch (error: unknown) {
      write("\n");
      throw error;
    }
    write(`${answer === "enter" ? (fallback ? "y" : "n") : answer}\n`);
    if (answer === "y") return true;
    if (answer === "n") return false;
    if (answer === "enter") return fallback;
    if (answer === "d" && showDiff) showDiff();
  }
}

export async function confirmPrompt(
  question: string,
  policy: InteractionPolicy,
  promptFactory?: () => PromptIO,
): Promise<boolean> {
  return withPrompt(
    "confirmation requires an interactive terminal",
    policy,
    async (prompt) => {
      const answer = (await prompt.question(`${question} [y/N] `))
        .trim()
        .toLowerCase();
      return answer === "y" || answer === "yes";
    },
    promptFactory,
  );
}

export async function selectPrompt<T extends string>(
  question: string,
  choices: readonly Choice<T>[],
  policy: InteractionPolicy,
  promptFactory?: () => PromptIO,
): Promise<T> {
  requireChoices(choices, "selection requires at least one choice");
  return withPrompt(
    "selection requires an interactive terminal",
    policy,
    async (prompt) => {
      prompt.writeLine(question);
      renderChoices(prompt, choices);
      return parseChoice(await prompt.question("Select action: "), choices);
    },
    promptFactory,
  );
}

export async function multiSelectPrompt<T extends string>(
  question: string,
  choices: readonly Choice<T>[],
  policy: InteractionPolicy,
  promptFactory?: () => PromptIO,
): Promise<readonly T[]> {
  requireChoices(choices, "multi-select requires at least one choice");
  return withPrompt(
    "multi-select requires an interactive terminal",
    policy,
    async (prompt) => {
      prompt.writeLine(question);
      renderChoices(prompt, choices);
      prompt.writeLine(
        "Enter comma-separated numbers or values. Leave empty for none.",
      );
      return parseMultiChoice(
        await prompt.question("Select choices: "),
        choices,
      );
    },
    promptFactory,
  );
}

export async function searchSelectPrompt<T extends string>(
  question: string,
  choices: readonly Choice<T>[],
  policy: InteractionPolicy,
  promptFactory?: () => PromptIO,
): Promise<T> {
  requireChoices(choices, "search selection requires at least one choice");
  return withPrompt(
    "search selection requires an interactive terminal",
    policy,
    async (prompt) => {
      prompt.writeLine(question);
      const query = await prompt.question("Search: ");
      const matches = searchChoices(query, choices);
      requireChoices(matches, "search did not match any choices");
      renderChoices(prompt, matches);
      return parseChoice(await prompt.question("Select action: "), matches);
    },
    promptFactory,
  );
}

export async function textInputPrompt(
  question: string,
  policy: InteractionPolicy,
  promptFactory?: () => PromptIO,
): Promise<string> {
  return withPrompt(
    "text input requires an interactive terminal",
    policy,
    async (prompt) => {
      return validateTextInput(await prompt.question(`${question}: `));
    },
    promptFactory,
  );
}

export async function secretInputPrompt(
  question: string,
  policy: InteractionPolicy,
  promptFactory?: () => PromptIO,
): Promise<string> {
  return await withPrompt(
    "secret input requires an interactive terminal",
    policy,
    async (prompt) => {
      const answer = await prompt.question(`${question}: `);
      if (answer.trim() === "") throw new PromptCancelled("empty secret");
      return answer.trim();
    },
    promptFactory ?? consoleSecretPrompt,
  );
}

export async function pathInputPrompt(
  question: string,
  policy: InteractionPolicy,
  options: { readonly portable?: boolean } = {},
  promptFactory?: () => PromptIO,
): Promise<string> {
  return withPrompt(
    "path input requires an interactive terminal",
    policy,
    async (prompt) => {
      return validatePathInput(await prompt.question(`${question}: `), options);
    },
    promptFactory,
  );
}

/* backwards-compatible aliases used by existing command wiring */
export const multiSelect = multiSelectPrompt;
export const searchSelect = searchSelectPrompt;
export const textInput = textInputPrompt;
export const pathInput = pathInputPrompt;

/*
 * Deprecated spellings kept inside this module boundary while callers migrate to
 * the explicit *Prompt names above.
 */
export const confirm = confirmPrompt;
export const select = selectPrompt;
