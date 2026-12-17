import "reflect-metadata";
import { randomUUID } from "node:crypto";
import { DataType, newDb } from "pg-mem";
import type { DataSource } from "typeorm";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { escapeLike } from "./gen/common/server/persistence/read-conditions.ts";
import { DraftEntity } from "./gen/drafts/schema/entities/draft.entity.ts";
import { WorkspaceEntity } from "./gen/drafts/schema/entities/workspace.entity.ts";
import { SearchDraftsUseCase } from "./gen/drafts/features/drafts/search-drafts.use-case.ts";
import { GetDraftUseCase } from "./gen/drafts/features/drafts/get-draft.use-case.ts";
import { RecentDraftsUseCase } from "./gen/drafts/features/drafts/recent-drafts.use-case.ts";

let ds: DataSource;
const caller = { trusted: {} };
const w1 = randomUUID();
beforeAll(async () => {
  const db = newDb({ autoCreateForeignKeyIndices: true });
  db.public.registerFunction({ name: "current_database", implementation: () => "dryv" });
  db.public.registerFunction({ name: "version", implementation: () => "PostgreSQL 16" });
  db.createSchema("drafts");
  ds = await db.adapters.createTypeormDataSource({ type: "postgres", entities: [DraftEntity, WorkspaceEntity] });
  await ds.initialize();
  await ds.synchronize();
  await ds.getRepository(WorkspaceEntity).save({ id: w1, name: "Main" });
  const rows = [
    ["alpha", "open", 5], ["beta", "open", 1], ["gamma", "closed", null], ["delta", "open", 9], ["a_b%", "closed", 3],
  ] as const;
  for (const [title, status, score] of rows)
    await ds.getRepository(DraftEntity).save({ id: randomUUID(), title, status, score, workspaceId: w1 });
});
afterAll(async () => { await ds?.destroy(); });

describe("generated reads", () => {
  it("filters, orders and pages", async () => {
    const use = new SearchDraftsUseCase(ds);
    const all = await use.execute({}, caller);
    expect(all.total).toBe(5);
    expect(all.items.map((i) => i.title)).toEqual(["a_b%", "alpha", "beta", "delta", "gamma"]);
    expect(all.size).toBe(10);
    const page = await use.execute({ limit: 2, offset: 1 }, caller);
    expect(page.items.map((i) => i.title)).toEqual(["alpha", "beta"]);
    expect(page.start).toBe(1);
    expect((await use.execute({ limit: 500 }, caller)).size).toBe(50);
    expect((await use.execute({ title: "a" }, caller)).items.length).toBe(5);
    expect(escapeLike("a_b%\\")).toBe("a\\_b\\%\\\\");
    expect((await use.execute({ statuses: ["closed"] }, caller)).total).toBe(2);
    expect((await use.execute({ statuses: [] }, caller)).total).toBe(0);
    expect((await use.execute({ score: 5 }, caller)).items.map((i) => i.title)).toEqual(["alpha", "delta"]);
    expect((await use.execute({ score: 5, statuses: ["open"], title: "l" }, caller)).total).toBe(2);
  });
  it("finds one or fails", async () => {
    const use = new GetDraftUseCase(ds);
    const one = await ds.getRepository(DraftEntity).findOneByOrFail({ title: "beta" });
    expect((await use.execute({ id: one.id }, caller)).title).toBe("beta");
    await expect(use.execute({ id: randomUUID() }, caller)).rejects.toMatchObject({ status: 404 });
  });
  it("bounds an unpaged list", async () => {
    const rows = await new RecentDraftsUseCase(ds).execute({}, caller);
    expect(rows.map((r) => r.title)).toEqual(["gamma", "delta", "beta", "alpha", "a_b%"]);
  });
});

import { StatusCountsUseCase } from "./gen/drafts/features/drafts/status-counts.use-case.ts";
import { StatusesUseCase } from "./gen/drafts/features/drafts/statuses.use-case.ts";
describe("grouped reads", () => {
  it("groups with summaries", async () => {
    const rows = await new StatusCountsUseCase(ds).execute({}, caller);
    expect(rows).toEqual([
      { status: "closed", drafts: 2, best: 3 },
      { status: "open", drafts: 3, best: 9 },
    ]);
  });
  it("selects distinct values", async () => {
    expect(await new StatusesUseCase(ds).execute({}, caller)).toEqual([{ status: "closed" }, { status: "open" }]);
  });
});

import { FlexDraftsUseCase } from "./gen/drafts/features/drafts/flex-drafts.use-case.ts";
describe("dynamic reads", () => {
  it("sorts, searches and selects", async () => {
    const use = new FlexDraftsUseCase(ds);
    expect((await use.execute({ sort: "-title" }, caller)).map((r: any) => r.title)[0]).toBe("gamma");
    expect((await use.execute({ q: "ALP" }, caller)).map((r: any) => r.title)).toEqual(["alpha"]);
    expect(Object.keys((await use.execute({ select: ["title"] }, caller))[0])).toEqual(["title"]);
    await expect(use.execute({ sort: "id" }, caller)).rejects.toMatchObject({ status: 400 });
    await expect(use.execute({ select: ["nope"] }, caller)).rejects.toMatchObject({ status: 400 });
  });
});

import { KeysetDraftsUseCase } from "./gen/drafts/features/drafts/keyset-drafts.use-case.ts";
describe("keyset reads", () => {
  it("walks every row once, in order", async () => {
    const use = new KeysetDraftsUseCase(ds);
    const seen: string[] = [];
    let after: string | undefined;
    for (let turn = 0; turn < 5; turn += 1) {
      const page: any = await use.execute({ limit: 2, after }, caller);
      seen.push(...page.items.map((i: any) => i.title));
      if (page.next === null) break;
      after = page.next;
    }
    expect(seen).toEqual(["a_b%", "alpha", "beta", "delta", "gamma"]);
    await expect(use.execute({ after: "###" }, caller)).rejects.toMatchObject({ status: 400 });
  });
});

import { MyDraftsUseCase } from "./gen/drafts/features/drafts/my-drafts.use-case.ts";
describe("record scope", () => {
  it("keeps to the caller's workspace and refuses a caller without one", async () => {
    const other = randomUUID();
    await ds.getRepository(WorkspaceEntity).save({ id: other, name: "Other" });
    await ds.getRepository(DraftEntity).save({ id: randomUUID(), title: "zeta", status: "open", score: 1, workspaceId: other });
    const use = new MyDraftsUseCase(ds);
    const mine = await use.execute({}, { trusted: { "#/policies/drafts.SignedIn": { workspace: other } } });
    expect(mine.map((r: any) => r.title)).toEqual(["zeta"]);
    await expect(use.execute({}, caller)).rejects.toMatchObject({ status: 403 });
    await expect(use.execute({}, { trusted: { "#/policies/drafts.SignedIn": { workspace: " " } } })).rejects.toMatchObject({ status: 403 });
  });
});
