import "reflect-metadata";
import { expect, test } from "bun:test";
import { Global, Module } from "@nestjs/common";
import { Test } from "@nestjs/testing";
import { DataSource } from "typeorm";
import { AppModule } from "#app/app.module";
import {
  PersistencePolicyResolver,
  PersistenceRuntime,
} from "#runtime/persistence.runtime";
import { TypeOrmConnection } from "#runtime/typeorm-connection";
import type { TrustedContext } from "#runtime/persistence.types";
import { ListRoute } from "#server/reference/features/catalog/list.route";
class Policies extends PersistencePolicyResolver {
  async resolve(): Promise<TrustedContext> {
    return { principal: null, policies: new Map() };
  }
}
const source = new DataSource({
  type: "postgres",
  url: process.env.DRYV_MIGRATION_TEST_URL,
});
@Global()
@Module({
  providers: [
    {
      provide: PersistenceRuntime,
      useFactory: () => new PersistenceRuntime(new TypeOrmConnection(source)),
    },
    { provide: PersistencePolicyResolver, useClass: Policies },
  ],
  exports: [PersistenceRuntime, PersistencePolicyResolver],
})
class RuntimeModule {}
test("generated NestJS routes reach typed repositories and validate calendar query dates", async () => {
  await source.initialize();
  try {
    await source.query("CREATE SCHEMA repository_proof");
    await source.query(
      "CREATE TABLE repository_proof.schemes(code text PRIMARY KEY); INSERT INTO repository_proof.schemes VALUES ('KE'),('TZ')",
    );
    const module = await Test.createTestingModule({
      imports: [RuntimeModule, AppModule],
    }).compile();
    const app = module.createNestApplication();
    try {
      await app.listen(0, "127.0.0.1");
      const address = await app.getUrl();
      expect(ListRoute).toMatchObject({ method: "GET", path: "/schemes" });
      const response = await fetch(address + "/schemes?prefix=K&on=2026-02-28");
      expect(response.status).toBe(200);
      expect(await response.json()).toEqual([{ schemeCode: "KE" }]);
      expect(
        (await fetch(address + "/schemes?prefix=K&on=2026-02-30")).status,
      ).toBe(400);
    } finally {
      await app.close();
    }
  } finally {
    await source.query("DROP SCHEMA repository_proof CASCADE");
    await source.destroy();
  }
}, 30000);
