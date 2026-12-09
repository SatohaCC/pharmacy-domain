import type { ZodType, z } from "zod";
import { ApiError } from "./apiClient";
import type { components } from "./schema";

export type OpenApiComponentSchemaName = keyof components["schemas"];
export type OpenApiComponentSchema<Name extends OpenApiComponentSchemaName> =
  components["schemas"][Name];

type IsPlainObject<T> = [NonNullable<T>] extends [object]
  ? [NonNullable<T>] extends [readonly unknown[]]
    ? false
    : [NonNullable<T>] extends [(...args: never[]) => unknown]
      ? false
      : keyof NonNullable<T> extends never
        ? false
        : true
  : false;

type AllKeys<T> = T extends unknown ? keyof T : never;

type ExcessKeysError<Actual, Expected> = [NonNullable<Actual>] extends [readonly (infer AItem)[]]
  ? [NonNullable<Expected>] extends [readonly (infer EItem)[]]
    ? ExcessKeysError<AItem, EItem>
    : never
  : IsPlainObject<Actual> extends true
    ? IsPlainObject<Expected> extends true
      ? string extends keyof NonNullable<Expected>
        ? NonNullable<Actual> extends Record<string, infer AVal>
          ? NonNullable<Expected> extends Record<string, infer EVal>
            ? ExcessKeysError<AVal, EVal>
            : never
          : never
        : [Exclude<AllKeys<NonNullable<Actual>>, AllKeys<NonNullable<Expected>>>] extends [never]
          ? {
              [K in keyof NonNullable<Actual> & keyof NonNullable<Expected>]: ExcessKeysError<
                NonNullable<Actual>[K],
                NonNullable<Expected>[K]
              >;
            }[keyof NonNullable<Actual> & keyof NonNullable<Expected>] extends infer ChildErr
            ? [ChildErr] extends [never]
              ? never
              : ChildErr
            : never
          : {
              readonly __excessKeysNotInOpenApi: Exclude<
                AllKeys<NonNullable<Actual>>,
                AllKeys<NonNullable<Expected>>
              >;
            }
      : never
    : never;

/** OpenAPI 型（Expected）と Zod スキーマの入出力・余剰キーが一致することをコンパイル時に検証する。 */
export type VerifyZodSchema<Expected, Schema extends ZodType> = [Expected] extends [z.input<Schema>]
  ? [z.output<Schema>] extends [Expected]
    ? [Expected] extends [z.output<Schema>]
      ? [ExcessKeysError<z.output<Schema>, Expected>] extends [never]
        ? unknown
        : ExcessKeysError<z.output<Schema>, Expected>
      : { readonly __missingInZodOutput: Exclude<Expected, z.output<Schema>> }
    : { readonly __unexpectedZodOutput: Exclude<z.output<Schema>, Expected> }
  : { readonly __openapiInputNotAcceptedByZod: Exclude<Expected, z.input<Schema>> };

/** 任意の API 型（Expected）に対して双方向一致を強制した Zod スキーマを定義する。 */
export function defineApiSchema<Expected>() {
  return <Schema extends ZodType>(schema: Schema & VerifyZodSchema<Expected, Schema>): Schema =>
    schema;
}

/** OpenAPI コンポーネント型（schema.d.ts）に対して双方向一致を強制した Zod スキーマを定義する。 */
export function defineOpenApiSchema<Name extends OpenApiComponentSchemaName>() {
  return defineApiSchema<OpenApiComponentSchema<Name>>();
}

/** Zod の検証失敗を API クライアントの応答エラーに変換する。 */
export function parseZodResponse<T>(schema: ZodType<T>, data: unknown): T {
  const result = schema.safeParse(data);
  if (!result.success) {
    throw new ApiError(result.error.issues[0]?.message ?? "API の応答形式が不正です。", {
      code: "INVALID_RESPONSE",
      cause: result.error,
    });
  }
  return result.data;
}
