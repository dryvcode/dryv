import { expect, test } from "bun:test";
import type { Choice, PromptIO } from "#root/src/cli/interaction.js";
import {
  confirmPrompt,
  defaultInteractionPolicy,
  InputRequired,
  InteractionPolicy,
  multiSelectPrompt,
  PromptCancelled,
  parseMultiChoice,
  pathInputPrompt,
  searchChoices,
  searchSelectPrompt,
  secretInputPrompt,
  selectPrompt,
  textInputPrompt,
  validatePathInput,
  validateTextInput,
} from "#root/src/cli/interaction.js";

const interactivePolicy = new InteractionPolicy({
  input: true,
  yes: false,
  json: false,
  quiet: false,
  stdinTTY: true,
  stdoutTTY: true,
  ci: false,
});

const choices: readonly Choice<
  "server" | "entities" | "client" | "validation"
>[] = [
  { value: "server", label: "Server API", description: "backend endpoints" },
  { value: "entities", label: "TypeORM entities" },
  { value: "client", label: "Dart client" },
  {
    value: "validation",
    label: "Validation",
    description: "request constraints",
  },
];

function fakePrompt(answers: readonly (string | Error)[]): () => PromptIO {
  const pending = [...answers];
  return () => ({
    writeLine: () => {},
    question: async () => {
      const answer = pending.shift();
      if (answer instanceof Error) throw answer;
      return answer ?? "";
    },
    close: () => {},
  });
}

test("interaction policy allows prompts only for human TTY sessions", () => {
  expect(
    defaultInteractionPolicy({
      input: true,
      yes: false,
      json: false,
      quiet: false,
      stdinTTY: true,
      stdoutTTY: true,
      ci: false,
    }).canPrompt,
  ).toBe(true);

  const blocked = [
    { input: false },
    { yes: true },
    { json: true },
    { quiet: true },
    { stdinTTY: false },
    { stdoutTTY: false },
    { ci: true },
  ];
  for (const override of blocked) {
    expect(
      defaultInteractionPolicy({
        input: true,
        yes: false,
        json: false,
        quiet: false,
        stdinTTY: true,
        stdoutTTY: true,
        ci: false,
        ...override,
      }).canPrompt,
    ).toBe(false);
  }
});

test("confirm prompt returns explicit yes and defaults everything else to no", async () => {
  await expect(
    confirmPrompt("Continue?", interactivePolicy, fakePrompt(["yes"])),
  ).resolves.toBe(true);
  await expect(
    confirmPrompt("Continue?", interactivePolicy, fakePrompt(["n"])),
  ).resolves.toBe(false);
});

test("select prompt returns typed choices by number or value", async () => {
  await expect(
    selectPrompt("Choose", choices, interactivePolicy, fakePrompt(["2"])),
  ).resolves.toBe("entities");
  await expect(
    selectPrompt("Choose", choices, interactivePolicy, fakePrompt(["client"])),
  ).resolves.toBe("client");
});

test("multi-select prompt returns explicit selected values without duplicates", async () => {
  expect(parseMultiChoice("1, validation, 1", choices)).toEqual([
    "server",
    "validation",
  ]);
  await expect(
    multiSelectPrompt(
      "Choose",
      choices,
      interactivePolicy,
      fakePrompt(["1,4"]),
    ),
  ).resolves.toEqual(["server", "validation"]);
});

test("search selection filters choices before typed selection", async () => {
  expect(
    searchChoices("typeorm", choices).map((choice) => choice.value),
  ).toEqual(["entities"]);
  await expect(
    searchSelectPrompt(
      "Select a pack",
      choices,
      interactivePolicy,
      fakePrompt(["dart", "1"]),
    ),
  ).resolves.toBe("client");
});

test("text and path inputs validate only local shape", async () => {
  expect(validateTextInput("  name  ")).toBe("name");
  expect(validatePathInput("src/generated", { portable: true })).toBe(
    "src/generated",
  );
  expect(() => validateTextInput(" ")).toThrow(PromptCancelled);
  expect(() => validatePathInput("/tmp/generated", { portable: true })).toThrow(
    PromptCancelled,
  );
  expect(() => validatePathInput("../generated", { portable: true })).toThrow(
    PromptCancelled,
  );

  await expect(
    textInputPrompt("Name", interactivePolicy, fakePrompt(["  dryv  "])),
  ).resolves.toBe("dryv");
  await expect(
    pathInputPrompt(
      "Path",
      interactivePolicy,
      { portable: true },
      fakePrompt(["src/out"]),
    ),
  ).resolves.toBe("src/out");
});

test("all prompt primitives respect non-interactive policy", async () => {
  const blocked = defaultInteractionPolicy({
    input: false,
    yes: false,
    json: false,
    quiet: false,
    stdinTTY: true,
    stdoutTTY: true,
    ci: false,
  });

  await expect(
    confirmPrompt("Continue?", blocked, fakePrompt(["yes"])),
  ).rejects.toThrow(InputRequired);
  await expect(
    selectPrompt("Choose", choices, blocked, fakePrompt(["1"])),
  ).rejects.toThrow(InputRequired);
  await expect(
    multiSelectPrompt("Choose", choices, blocked, fakePrompt(["1"])),
  ).rejects.toThrow(InputRequired);
  await expect(
    searchSelectPrompt("Choose", choices, blocked, fakePrompt(["", "1"])),
  ).rejects.toThrow(InputRequired);
  await expect(
    textInputPrompt("Name", blocked, fakePrompt(["x"])),
  ).rejects.toThrow(InputRequired);
  await expect(
    secretInputPrompt("API key", blocked, fakePrompt(["x"])),
  ).rejects.toThrow(InputRequired);
  await expect(
    pathInputPrompt("Path", blocked, {}, fakePrompt(["x"])),
  ).rejects.toThrow(InputRequired);
});

test("prompt primitives convert ctrl-c and eof into cancellation", async () => {
  const abort = new Error("The operation was aborted");
  abort.name = "AbortError";
  await expect(
    confirmPrompt("Continue?", interactivePolicy, fakePrompt([abort])),
  ).rejects.toThrow(PromptCancelled);
  await expect(
    selectPrompt("Choose", choices, interactivePolicy, fakePrompt([""])),
  ).rejects.toThrow(PromptCancelled);
  await expect(
    textInputPrompt("Name", interactivePolicy, fakePrompt([new Error("EOF")])),
  ).rejects.toThrow(PromptCancelled);
});

test("interaction policy fails immediately when prompting is unavailable", () => {
  const policy = new InteractionPolicy({
    input: false,
    yes: false,
    json: false,
    quiet: false,
    stdinTTY: true,
    stdoutTTY: true,
    ci: false,
  });

  expect(() => policy.requirePrompt("need a choice")).toThrow(InputRequired);
});

test("secret input accepts a value without echoing it through prompt output", async () => {
  const output: string[] = [];
  const prompt: PromptIO = {
    writeLine: (message) => output.push(message),
    question: async () => "  secret-value  ",
    close: () => {},
  };
  await expect(
    secretInputPrompt("API key", interactivePolicy, () => prompt),
  ).resolves.toBe("secret-value");
  expect(output).toEqual([]);
});
