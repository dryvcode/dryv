import "reflect-metadata";
import { afterAll, beforeAll, expect, test } from "bun:test";
import {
  NotFoundException,
  ValidationPipe,
  type INestApplication,
} from "@nestjs/common";
import { Test } from "@nestjs/testing";
import {
  CoreUserManagementController,
  CoreUserManagementModule,
  CoreUserManagementServiceScopeResolverToken,
  CoreUserManagementService,
} from "#root/out/backend/server/src/index.js";
import type {
  DeleteUserScopeContext,
  GetUserScopeContext,
  ListUsersScopeContext,
  UpdateUserScopeContext,
} from "#root/out/backend/server/src/index.js";
import type {
  CreateUserRequestDto,
  UpdateUserRequestDto,
  UserPageDto,
  UserProfileDto,
  UserQueryDto,
  UserReadDto,
} from "#root/out/backend/dtos/src/index.js";
import { UserStatus } from "#root/out/backend/dtos/src/enums/user-status.enum.js";

const userId = "7f1c1f52-2f58-4a4e-9b43-0c1a3c1b0a11";
const externalCustomerId = "0f7a0e6e-54b8-4d1e-8a52-6f3fdbd6e7d2";
const saved: UserReadDto = {
  id: userId,
  externalCustomerId,
  displayName: "Ada",
  status: UserStatus.ACTIVE,
  createdAt: "2026-09-25T08:00:00Z",
};

let resolvedScopeValue: string | undefined = userId;

function selectedUser(id: string, scopeValue: string | undefined) {
  return [saved].find((user) => user.id === id && user.id === scopeValue);
}

class InMemoryUsers extends CoreUserManagementService {
  async createUser(input: CreateUserRequestDto): Promise<UserProfileDto> {
    return { ...saved, ...input, id: userId };
  }

  async getUser(scope: GetUserScopeContext, id: string): Promise<UserReadDto> {
    const user = selectedUser(id, scope.binding0);
    if (!user) throw new NotFoundException();
    return user;
  }

  async updateUser(
    scope: UpdateUserScopeContext,
    id: string,
    update: UpdateUserRequestDto,
  ): Promise<UserReadDto> {
    const user = selectedUser(id, scope.binding0);
    if (!user) throw new NotFoundException();
    return { ...user, ...update };
  }

  async listUsers(
    scope: ListUsersScopeContext,
    query: UserQueryDto,
  ): Promise<UserPageDto> {
    const items = [saved].filter(
      (user) =>
        user.id === scope.binding0 &&
        (query.displayName === undefined ||
          query.displayName === user.displayName),
    );
    return { items, total: items.length };
  }

  async deleteUser(scope: DeleteUserScopeContext, id: string): Promise<void> {
    if (!selectedUser(id, scope.binding0)) throw new NotFoundException();
  }
}

let app: INestApplication;
let client: typeof import("#root/out/web/lib/operations.js");

beforeAll(async () => {
  const moduleRef = await Test.createTestingModule({
    controllers: [CoreUserManagementController],
    providers: [
      { provide: CoreUserManagementService, useClass: InMemoryUsers },
      {
        provide: CoreUserManagementServiceScopeResolverToken,
        useValue: {
          resolveDeleteUser: async () => ({
            binding0: resolvedScopeValue as string,
          }),
          resolveGetUser: async () => ({
            binding0: resolvedScopeValue as string,
          }),
          resolveListUsers: async () => ({
            binding0: resolvedScopeValue as string,
          }),
          resolveUpdateUser: async () => ({
            binding0: resolvedScopeValue as string,
          }),
        },
      },
    ],
  }).compile();
  app = moduleRef.createNestApplication();
  app.setGlobalPrefix("api");
  app.useGlobalPipes(
    new ValidationPipe({
      transform: true,
      whitelist: true,
      forbidNonWhitelisted: true,
    }),
  );
  await app.listen(0, "127.0.0.1");
  process.env.NEXT_PUBLIC_DRYV_API_URL = await app.getUrl();
  client = await import("#root/out/web/lib/operations.js");
});

afterAll(async () => app?.close());

test("generated operation client calls create, update, detail and list routes on the generated NestJS controller", async () => {
  const created = await client.createUser({
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      externalCustomerId,
      displayName: saved.displayName,
    }),
  });
  expect(created).toMatchObject({ id: userId, displayName: "Ada" });

  const updated = await client.updateUser(userId, {
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ displayName: "Ada Byron" }),
  });
  expect(updated).toMatchObject({ id: userId, displayName: "Ada Byron" });

  const invalidUpdate = await fetch(
    `${process.env.NEXT_PUBLIC_DRYV_API_URL}/api/users/${userId}`,
    {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ displayName: "Ada Byron", id: "not-allowed" }),
    },
  );
  expect(invalidUpdate.status).toBe(400);
  const createOnlyUpdate = await fetch(
    `${process.env.NEXT_PUBLIC_DRYV_API_URL}/api/users/${userId}`,
    {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ displayName: "Ada Byron", externalCustomerId }),
    },
  );
  expect(createOnlyUpdate.status).toBe(400);

  const detail = await client.getUser(userId);
  expect(detail).toMatchObject({ id: userId, externalCustomerId });
  const outOfScopeDetail = await fetch(
    `${process.env.NEXT_PUBLIC_DRYV_API_URL}/api/users/not-${userId}`,
  );
  expect(outOfScopeDetail.status).toBe(404);
  const outOfScopeUpdate = await fetch(
    `${process.env.NEXT_PUBLIC_DRYV_API_URL}/api/users/not-${userId}`,
    {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ displayName: "Out of scope" }),
    },
  );
  expect(outOfScopeUpdate.status).toBe(404);
  expect(
    (
      await fetch(
        `${process.env.NEXT_PUBLIC_DRYV_API_URL}/api/users/${userId}`,
        { method: "DELETE" },
      )
    ).status,
  ).toBe(200);

  const listed = await client.listUsers();
  expect(listed).toEqual({ items: [saved], total: 1 });
  expect(
    await (
      await fetch(
        `${process.env.NEXT_PUBLIC_DRYV_API_URL}/api/users?displayName=Nobody`,
      )
    ).json(),
  ).toEqual({ items: [], total: 0 });
  const scopedAlias = await fetch(
    `${process.env.NEXT_PUBLIC_DRYV_API_URL}/api/users?userId=${userId}`,
  );
  expect(scopedAlias.status).toBe(400);
  expect(await scopedAlias.json()).toMatchObject({
    code: "operation.scope_filter_forbidden",
    field: "userId",
  });
});

test("scoped module registration requires a resolver and absent trusted values fail closed", async () => {
  expect(() =>
    CoreUserManagementModule.register(InMemoryUsers, undefined as never),
  ).toThrow("a scope resolver is required");
  resolvedScopeValue = undefined;
  const missingValue = await fetch(
    `${process.env.NEXT_PUBLIC_DRYV_API_URL}/api/users`,
  );
  expect(missingValue.status).toBe(500);
  resolvedScopeValue = userId;
});
