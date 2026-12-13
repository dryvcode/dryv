export const TEMPLATE_PROTOCOL_VERSION = "dryv.templates/v1alpha1" as const;
export const TEMPLATE_SERVER_KIND = "TEMPLATE_SERVER" as const;

export type JsonScalar = string | number | boolean | null;
export type JsonValue = JsonScalar | readonly JsonValue[] | JsonObject;

export interface JsonObject {
  readonly [key: string]: JsonValue;
}
