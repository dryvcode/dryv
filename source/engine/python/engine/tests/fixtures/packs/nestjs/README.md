# NestJS backend pack

Generates, for every feature with HTTP operations:

- an abstract `<Group><Feature>Service` that handwritten code implements;
- a `<Group><Feature>Controller` that routes each `http` facet (`GET /users/{id}` → `@Get("/users/:id")`) and delegates to the service;
- a `<Group><Feature>Module.register(Implementation)` that binds the two.

It doesn't generate DTOs or entities itself. It imports them through slots the project binds. Operations that use `read`, `create`, `edit`, or `query` projection Schemas therefore receive the corresponding generated type instead of the storage Schema:

```yaml
packs:
  dtos: { source: …/class-validator }
  entities: { source: …/typeorm }
  server:
    source: …/nestjs
    bind:
      schema.validation: { $ref: "#/packs/dtos" } # or zod / joi
      schema.persistence: { $ref: "#/packs/entities" } # optional
```

| Bound validation pack | Parameters and results    | Validation                                |
| --------------------- | ------------------------- | ----------------------------------------- |
| class-validator       | DTO classes               | Nest's global `ValidationPipe`            |
| zod                   | `z.infer<typeof XSchema>` | generated `SchemaValidationPipe(XSchema)` |
| joi                   | `Record<string, unknown>` | generated `SchemaValidationPipe(XSchema)` |

When persistence is bound, the feature module registers the entities its operations use with `TypeOrmModule.forFeature([...])`. The pipe duck-types zod and Joi, so the output compiles with whichever library the project uses.

An HTTP `query-object` binding becomes one typed `@Query()` parameter. The bound validation pack validates that projection as a whole, including rejecting fields excluded from the query projection. Named `query` bindings remain individual `@Query("name")` parameters.

## Scoped Operations

For a feature with scoped Operations, the generated module requires an application-owned resolver:

```ts
UserManagementModule.register(UserManagementService, {
  resolveListUsers: async () => ({ binding0: currentUserId }),
});
```

The generated resolver interface has one typed method per scoped Operation. Each returned `bindingN` corresponds to an explicit Policy-provided value and persisted target documented beside the generated type. The controller rejects submitted fields that map to scope-bound targets, including query-projection aliases, before invoking the service. It fails closed if a required resolver value is absent. Scoped service methods receive the typed scope object as a separate first argument; the handwritten application service combines trusted predicates conjunctively with ordinary filters. The pack does not evaluate Policies or build persistence queries. Unscoped feature modules retain `Module.register(Implementation)` and existing service signatures.

**Test:** `bun source/sdk/checks/packs.ts nestjs` renders the flagship IR twice (over class-validator + TypeORM, and over zod), typechecks both against the real framework, then boots them and sends valid and invalid requests.

Generated imports use configured destination import addressing when provided, otherwise the `#root/*` project-root alias. Configure that alias in TypeScript and the runtime/bundler (for example `"paths": {"#root/*": ["./*"]}`). Parent-relative imports are forbidden.
