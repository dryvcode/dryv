import {
  dryv,
  field,
  http,
  operation,
  property,
  readQuery,
  schema,
  storage,
  projection,
  policy,
  failure,
  body,
  query,
  fromInput,
  fromPolicy,
  self,
  respond,
  assign,
  mutation,
  generatedUuid,
  currentInstant,
  literalAssignment,
  databaseFailure,
  failureProfile,
  mapFailure,
} from "@dryvcode/author";

const reference = dryv
  .group({ name: "reference" })
  .facets({ storage: { store: "main" } });
const reads = reference.feature("Reads");
const { Id, Code, Text, Count, PageNumber, Instant } = reference.properties({
  Id: property.string.uuid(),
  Code: property.string(),
  Text: property.string(),
  Count: property.number.integer({ bits: 64 }).range({ min: 0 }),
  PageNumber: property.number.integer({ bits: 64 }),
  Instant: property.temporal.instant({ precision: "microsecond" }),
});
const { NotFound, Conflict, Invalid, Denied } = reference.failures({
  NotFound: failure("record_missing").description(
    "The requested record does not exist.",
  ),
  Conflict: failure("record_conflict").description(
    "The record conflicts with existing data.",
  ),
  Invalid: failure("invalid_reference").description(
    "The referenced record or required value is missing.",
  ),
  Denied: failure("denied").description("Access denied."),
});
const StandardHttp = failureProfile().http(
  mapFailure(NotFound, 404),
  mapFailure(Conflict, 409),
  mapFailure(Invalid, 422),
  mapFailure(Denied, 403),
);
const PostgresWrites = failureProfile().database(
  databaseFailure("unique", Conflict),
  databaseFailure("foreign-key", Invalid),
  databaseFailure("not-null", Invalid),
  databaseFailure("check", Invalid),
  databaseFailure("exclusion", Conflict),
  databaseFailure("referenced", Conflict),
);
reads.failureDefaults(StandardHttp);
const { Tenant } = reference.policies({
  Tenant: policy().provides({ tenantId: Id }),
});
const Scheme = reference
  .schema("Scheme", {
    id: field(Id).system(),
    code: field(Code),
    title: field(Text),
    tenantId: field(Id).context(),
  })
  .role("entity")
  .facets({
    storage: storage("schemes")
      .namespace("reference")
      .primaryKey("id")
      .unique("code"),
  })
  .asRef();
const Value = reference
  .schema("Value", {
    id: field(Id).system(),
    code: field(Code),
    label: field(Text),
    tenantId: field(Id).context(),
    schemeId: field(Id).relation({
      target: Scheme.fields.id,
      cardinality: "many-to-one",
    }),
  })
  .role("entity")
  .facets({
    storage: storage("values")
      .namespace("reference")
      .primaryKey("id")
      .unique("schemeId", "code"),
  })
  .asRef();
const { Schemes, Values, Lookup } = reads.queries({
  Schemes: readQuery
    .from(Scheme)
    .params({
      prefix: { value: Code, optional: true },
      childPrefix: { value: Code, optional: true },
      limit: PageNumber,
      offset: PageNumber,
    })
    .where((row, args) => [row.fields.code.compare("prefix", args.prefix)])
    .select((row, args) => ({
      id: row.fields.id,
      code: row.fields.code,
      title: row.fields.title,
      values: row.reverse(Value.fields.schemeId, Value).select(
        (child) => ({
          id: child.fields.id,
          code: child.fields.code,
          label: child.fields.label,
        }),
        (child) => [
          child.fields.code.order("asc"),
          child.fields.id.order("asc"),
        ],
      ),
      count: row.reverse(Value.fields.schemeId, Value).count(Count),
      filteredCount: row
        .reverse(Value.fields.schemeId, Value)
        .count(Count, (child) => [
          child.fields.code.compare("prefix", args.childPrefix),
        ]),
    }))
    .orderBy((row) => [
      row.fields.code.order("asc"),
      row.fields.id.order("asc"),
    ])
    .page((args) => ({
      limit: args.limit,
      offset: args.offset,
      maxLimit: 200,
    })),
  Values: readQuery
    .from(Value)
    .params({ schemeId: Id })
    .where((row, args) => [row.fields.schemeId.eq(args.schemeId)])
    .select((row) => ({
      id: row.fields.id,
      code: row.fields.code,
      label: row.fields.label,
    }))
    .orderBy((row) => [
      row.fields.code.order("asc"),
      row.fields.id.order("asc"),
    ]),
  Lookup: readQuery
    .from(Value)
    .params({ schemeCode: Code, valueCode: Code })
    .where((row, args) => [
      row.follow(Value.fields.schemeId, Scheme).fields.code.eq(args.schemeCode),
      row.fields.code.eq(args.valueCode),
    ])
    .select((row) => ({
      id: row.fields.id,
      code: row.fields.code,
      label: row.fields.label,
      scheme: row.follow(Value.fields.schemeId, Scheme).select((joined) => ({
        code: joined.fields.code,
        title: joined.fields.title,
      })),
    }))
    .zeroOrOne(),
});
const { SchemeRow, ValueRow, LookupResult } = reads.schemas({
  SchemeRow: schema.fromQuery(Schemes),
  ValueRow: schema.fromQuery(Values),
  LookupResult: schema.fromQuery(Lookup),
});
const { Page } = reads.schemas({
  Page: schema({
    values: field(SchemeRow).array(),
    total: field(Count),
    limit: field(PageNumber),
    offset: field(PageNumber),
  }),
});
const { ListInput } = reads.schemas({
  ListInput: schema({
    prefix: field(Code).optional(),
    childPrefix: field(Code).optional(),
    limit: field(PageNumber),
    offset: field(PageNumber),
  }),
});
const list = reads.operation(
  "ListSchemes",
  operation()
    .role("list")
    .input(ListInput)
    .output(Page)
    .requires(Tenant)
    .scope({
      target: Scheme.fields.tenantId,
      source: { policy: Tenant, name: "tenantId" },
    })
    .query(Schemes, ({ inputField }) => ({
      parameters: {
        prefix: inputField("prefix"),
        childPrefix: inputField("childPrefix"),
        limit: inputField("limit"),
        offset: inputField("offset"),
      },
      envelope: {
        values: "rows",
        total: "total",
        limit: "limit",
        offset: "offset",
      },
    }))
    .facets(({ inputField, output }) => ({
      http: http("GET", "/schemes")
        .input(inputField("prefix"), query("prefix"))
        .input(inputField("childPrefix"), query("childPrefix"))
        .input(inputField("limit"), query("limit"))
        .input(inputField("offset"), query("offset"))
        .output(output),
    })),
);
const values = reads.operation(
  "ListValues",
  operation()
    .role("list")
    .input({ schemeId: Id })
    .output(ValueRow, { array: true })
    .requires(Tenant)
    .scope({
      target: Value.fields.tenantId,
      source: { policy: Tenant, name: "tenantId" },
    })
    .query(Values, ({ input }) => ({
      parameters: { schemeId: input.schemeId },
    }))
    .facets(({ input, output }) => ({
      http: http("GET", "/values")
        .input(input.schemeId, query("schemeId"))
        .output(output),
    })),
);
const lookup = reads.operation(
  "LookupValue",
  operation()
    .role("detail")
    .input({ schemeCode: Code, valueCode: Code })
    .output(LookupResult)
    .requires(Tenant)
    .scope({
      target: Value.fields.tenantId,
      source: { policy: Tenant, name: "tenantId" },
    })
    .query(Lookup, ({ input }) => ({
      parameters: { schemeCode: input.schemeCode, valueCode: input.valueCode },
      missing: NotFound,
    }))
    .facets(({ input, output }) => ({
      http: http("GET", "/lookup")
        .input(input.schemeCode, query("schemeCode"))
        .input(input.valueCode, query("valueCode"))
        .output(output),
    })),
);

const filesystem = dryv
  .group({ name: "filesystem" })
  .facets({ storage: { store: "main" } });
const folders = filesystem
  .feature("Folders")
  .failureDefaults(StandardHttp, { writes: PostgresWrites });
const Folder = filesystem
  .schema("Folder", {
    id: field(Id).system(),
    code: field(Code),
    label: field(Text).nullable(),
    tenantId: field(Id).context(),
    parentId: field(Id)
      .nullable()
      .relation({ target: self("id"), cardinality: "many-to-one" }),
    deletedAt: field(Instant).nullable(),
  })
  .role("entity")
  .facets({
    storage: storage("folders")
      .namespace("filesystem")
      .primaryKey("id")
      .unique("code"),
  })
  .asRef();
const { FolderRead, UpdateInput, DeleteInput } = folders.schemas({
  FolderRead: schema({}).projection(projection(Folder).read()),
  UpdateInput: schema({
    id: field(Id),
    code: field(Code).optional(),
    label: field(Text).nullable().optional(),
    parentId: field(Id).nullable().optional(),
  }),
  DeleteInput: schema({ id: field(Id) }),
});
const createShape = filesystem
  .schema("CreateInput", {
    code: field(Code).optional(),
    label: field(Text).nullable().optional(),
    parentId: field(Id).nullable().optional(),
  })
  .rule("AllowedLabel", (value) => value.label.ne("forbidden-label"));
const CreateInput = createShape.asRef();
const { NonEmptyCode, AllowCreate } = filesystem.expressions({
  NonEmptyCode: createShape.check((value) => value.code.ne(""), "input"),
  AllowCreate: createShape.check(
    (value) => value.code.ne("operation-denied"),
    "input",
  ),
});
const create = folders.operation(
  "CreateFolder",
  operation()
    .role("create")
    .input(CreateInput)
    .output(FolderRead)
    .authenticated()
    .requires(Tenant)
    .scope({
      target: Folder.fields.tenantId,
      source: { policy: Tenant, name: "tenantId" },
    })
    .check(NonEmptyCode, Invalid)
    .check(AllowCreate, Denied)
    .mutation(({ inputField }) =>
      mutation
        .create(Folder)
        .set(
          assign(Folder.fields.id, generatedUuid()),
          assign(Folder.fields.code, fromInput(inputField("code"))),
          assign(Folder.fields.label, fromInput(inputField("label"))),
          assign(Folder.fields.parentId, fromInput(inputField("parentId"))),
          assign(Folder.fields.tenantId, fromPolicy(Tenant, "tenantId")),
          assign(Folder.fields.deletedAt, literalAssignment(null)),
        )
        .returning(FolderRead),
    )
    .facets(({ input, output }) => ({
      http: http("POST", "/folders")
        .input(input, body())
        .output(output, respond(201)),
    })),
);
const update = folders.operation(
  "UpdateFolder",
  operation()
    .role("update")
    .input(UpdateInput)
    .output(FolderRead)
    .authenticated()
    .requires(Tenant)
    .scope({
      target: Folder.fields.tenantId,
      source: { policy: Tenant, name: "tenantId" },
    })
    .mutation(({ inputField }) =>
      mutation
        .update(Folder)
        .select(assign(Folder.fields.id, fromInput(inputField("id"))))
        .set(
          assign(Folder.fields.code, fromInput(inputField("code"))),
          assign(Folder.fields.label, fromInput(inputField("label"))),
          assign(Folder.fields.parentId, fromInput(inputField("parentId"))),
        )
        .returning(FolderRead)
        .missing(NotFound),
    )
    .facets(({ input, output }) => ({
      http: http("PATCH", "/folders").input(input, body()).output(output),
    })),
);
const hard = folders.operation(
  "DeleteFolder",
  operation()
    .role("delete")
    .input(DeleteInput)
    .authenticated()
    .requires(Tenant)
    .scope({
      target: Folder.fields.tenantId,
      source: { policy: Tenant, name: "tenantId" },
    })
    .mutation(({ inputField }) =>
      mutation
        .delete(Folder)
        .select(assign(Folder.fields.id, fromInput(inputField("id"))))
        .missing(NotFound),
    )
    .facets(({ input }) => ({
      http: http("DELETE", "/folders").input(input, body()),
    })),
);
const soft = folders.operation(
  "SoftDeleteFolder",
  operation()
    .role("delete")
    .input(DeleteInput)
    .output(FolderRead)
    .authenticated()
    .requires(Tenant)
    .scope({
      target: Folder.fields.tenantId,
      source: { policy: Tenant, name: "tenantId" },
    })
    .mutation(({ inputField }) =>
      mutation
        .softDelete(Folder)
        .select(assign(Folder.fields.id, fromInput(inputField("id"))))
        .set(assign(Folder.fields.deletedAt, currentInstant()))
        .returning(FolderRead)
        .missing(NotFound),
    )
    .facets(({ input, output }) => ({
      http: http("POST", "/folders/soft-delete")
        .input(input, body())
        .output(output),
    })),
);
const { VisibleFolders } = folders.queries({
  VisibleFolders: readQuery
    .from(Folder)
    .where((row) => [row.fields.deletedAt.isNull()])
    .select((row) => ({
      id: row.fields.id,
      code: row.fields.code,
      label: row.fields.label,
      parent: row.follow(Folder.fields.parentId, Folder).select((parent) => ({
        id: parent.fields.id,
        code: parent.fields.code,
      })),
    }))
    .orderBy((row) => [
      row.fields.code.order("asc"),
      row.fields.id.order("asc"),
    ]),
});
const { VisibleFolder } = folders.schemas({
  VisibleFolder: schema.fromQuery(VisibleFolders),
});
const visible = folders.operation(
  "ListFolders",
  operation()
    .role("list")
    .output(VisibleFolder, { array: true })
    .requires(Tenant)
    .scope({
      target: Folder.fields.tenantId,
      source: { policy: Tenant, name: "tenantId" },
    })
    .query(VisibleFolders)
    .facets(({ output }) => ({ http: http("GET", "/folders").output(output) })),
);
export default dryv
  .app({ name: "typed-database" })
  .stores({ main: {} })
  .accessStore("main", { write: true })
  .groups(reference, filesystem)
  .provides(list, values, lookup, create, update, hard, soft, visible);
