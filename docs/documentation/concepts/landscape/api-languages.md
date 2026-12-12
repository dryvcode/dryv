# API languages

These tools describe how programs talk to each other, then generate from that description.

| Tool                                                                         | What it does                                                                                                                                                                                                                           | Scope                     |
| ---------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------- |
| [Smithy](https://smithy.io/)                                                 | AWS's language for services and operations, including [streaming](https://smithy.io/2.0/spec/streaming.html). Generates clients, servers and docs through [code generators](https://smithy.io/2.0/guides/building-codegen/index.html). | Service interfaces        |
| [TypeSpec](https://typespec.io/docs/)                                        | Microsoft's language for APIs. Emits OpenAPI, [JSON Schema](https://typespec.io/docs/emitters/json-schema/reference/) and other outputs.                                                                                               | API shapes                |
| [AsyncAPI Generator](https://www.asyncapi.com/docs/tools/generator/template) | Uses templates to produce code and docs from AsyncAPI documents.                                                                                                                                                                       | Message-driven interfaces |
| [Buf](https://buf.build/docs/generate/)                                      | Runs Protobuf plugins, locally or remotely.                                                                                                                                                                                            | Messages and RPC services |
| [GraphQL Code Generator](https://the-guild.dev/graphql/codegen)              | Produces typed clients, resolvers and SDKs from a schema and operations.                                                                                                                                                               | GraphQL interfaces        |

## How Dryv differs

These languages focus on the boundary between programs. Dryv also models what sits behind and in front of it: stored data, policies, workflows and views. One operation can drive the route, the database model, the client call and the screen.

Output is shaped by templates in a pack, so changing it means editing a template.

## Using them together

| Path                                                                                                         | Status    |
| ------------------------------------------------------------------------------------------------------------ | --------- |
| Generate an OpenAPI 3.1 description with the `unit/documentation/openapi` pack and use it with OpenAPI tools | Available |
| Generate TypeSpec, Smithy, AsyncAPI, Protobuf or GraphQL files from a Dryv model                             | Planned   |
| Import an existing API description into a Dryv model                                                         | Planned   |
