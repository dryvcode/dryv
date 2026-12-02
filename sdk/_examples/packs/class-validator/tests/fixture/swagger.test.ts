import "reflect-metadata";
import { describe, expect, test } from "bun:test";

import { RegisterRequestDto } from "./swagger-out/src/index.ts";

describe("generated Swagger DTO metadata", () => {
  test("exposes required and optional property metadata", () => {
    const metadata = Reflect.getMetadata("swagger/apiModelPropertiesArray", RegisterRequestDto.prototype) as string[];
    expect(metadata).toContain(":firstName");
    const firstName = Reflect.getMetadata("swagger/apiModelProperties", RegisterRequestDto.prototype, "firstName");
    expect(firstName).toMatchObject({ required: true, nullable: false, type: String });
    const phone = Reflect.getMetadata("swagger/apiModelProperties", RegisterRequestDto.prototype, "phone");
    expect(phone).toMatchObject({ required: false, type: String });
  });
});
