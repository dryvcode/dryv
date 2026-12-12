# Data tools

These tools describe data and its rules.

| Tool                                                                       | What it does                                                                                                       | Scope                           |
| -------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ | ------------------------------- |
| [Prisma](https://www.prisma.io/docs/orm/prisma-schema/overview/generators) | A schema drives a typed client, custom generators and [migrations](https://www.prisma.io/docs/orm/prisma-migrate). | Database access                 |
| [Drizzle](https://orm.drizzle.team/docs/kit-overview)                      | Schemas in TypeScript, SQL migrations and database introspection.                                                  | Database access from TypeScript |
| [CUE](https://cuelang.org/docs/concept/how-cue-works-with-openapi/)        | A language for constraints that imports and exports OpenAPI schemas.                                               | Data and configuration          |

## How Dryv differs

In Dryv, data is one part of the model. The same schema that produces a database model also appears in operations, validation, clients and views. Persistence packs target ORMs in several languages, including TypeORM, SQLAlchemy, GORM, EF Core and SeaORM.

## Using them together

Keep using a data tool for what it does well, such as running migrations.

| Path                                                                           | Status    |
| ------------------------------------------------------------------------------ | --------- |
| Generate validation as JSON Schema with `unit/validation/json-schema`          | Available |
| Generate `schema.prisma`, Drizzle schemas or CUE definitions from a Dryv model | Planned   |
| Import an existing Prisma schema or database into a Dryv model                 | Planned   |
