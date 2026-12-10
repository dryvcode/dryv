import { expect, test } from "bun:test";
import { dryv, schema } from "#/index";

test("declarations remember the line that authored them", () => {
  const todo = schema({});
  dryv.group({ name: "todos" }).schemas({ Todo: todo });

  const origin = todo.toState().origin;
  expect(origin?.path).toBe(import.meta.path);
  expect(origin?.line).toBe(5);
});

test("an explicit origin replaces the captured one", () => {
  const todo = schema({}).origin({ path: "generated.ts", line: 3 });

  expect(todo.toState().origin).toEqual({ path: "generated.ts", line: 3 });
});
