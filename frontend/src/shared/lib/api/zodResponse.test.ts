import { describe, expect, it } from "vitest";
import { z } from "zod";
import { ApiError } from "./apiClient";
import { defineApiSchema, defineOpenApiSchema, parseZodResponse } from "./zodResponse";

describe("parseZodResponse", () => {
  it("スキーマに一致するデータをパースして返す", () => {
    const schema = z.object({ id: z.string(), count: z.number() });
    expect(parseZodResponse(schema, { id: "a", count: 2 })).toEqual({ id: "a", count: 2 });
  });

  it("スキーマ不一致時は INVALID_RESPONSE の ApiError を投げる", () => {
    const schema = z.object({ id: z.string() });
    let caught: unknown;
    try {
      parseZodResponse(schema, { id: 123 });
    } catch (error) {
      caught = error;
    }

    expect(caught).toBeInstanceOf(ApiError);
    expect((caught as ApiError).code).toBe("INVALID_RESPONSE");
  });
});

describe("defineApiSchema / defineOpenApiSchema", () => {
  it("OpenAPI 型と双方向に一致する Zod スキーマを受け入れる", () => {
    const healthSchema = defineOpenApiSchema<"HealthResponse">()(
      z.object({
        status: z.literal("ok"),
        service: z.string(),
      }),
    );

    expect(parseZodResponse(healthSchema, { status: "ok", service: "api" })).toEqual({
      status: "ok",
      service: "api",
    });

    interface WithOptional {
      name: string;
      note?: string;
    }

    const withDefaultSchema = defineApiSchema<WithOptional>()(
      z.object({
        name: z.string().default(""),
        note: z.string().optional(),
      }),
    );

    expect(parseZodResponse(withDefaultSchema, {})).toEqual({ name: "" });
  });

  it("OpenAPI 型との不整合（nullable・optional・enum・余剰キー）を型チェックで拒否する", () => {
    interface SampleContract {
      id: string;
      nullable_text: string | null;
      optional_nullable?: string | null;
      kind: "a" | "b";
    }

    // 1. string | null なのに nullable() を忘れた場合
    defineApiSchema<SampleContract>()(
      // @ts-expect-error nullable_text が null を許容していない
      z.object({
        id: z.string(),
        nullable_text: z.string(),
        optional_nullable: z.string().nullable().optional(),
        kind: z.enum(["a", "b"]),
      }),
    );

    // 2. optional なのに optional() を忘れた場合
    defineApiSchema<SampleContract>()(
      // @ts-expect-error optional_nullable が undefined を許容していない
      z.object({
        id: z.string(),
        nullable_text: z.string().nullable(),
        optional_nullable: z.string().nullable(),
        kind: z.enum(["a", "b"]),
      }),
    );

    // 3. 非 null string なのに余分に nullable() を付けた場合
    defineApiSchema<SampleContract>()(
      // @ts-expect-error id に余分な null が含まれている
      z.object({
        id: z.string().nullable(),
        nullable_text: z.string().nullable(),
        optional_nullable: z.string().nullable().optional(),
        kind: z.enum(["a", "b"]),
      }),
    );

    // 4. enum 値が OpenAPI より狭い場合
    defineApiSchema<SampleContract>()(
      // @ts-expect-error kind の "b" が欠落している
      z.object({
        id: z.string(),
        nullable_text: z.string().nullable(),
        optional_nullable: z.string().nullable().optional(),
        kind: z.enum(["a"]),
      }),
    );

    // 5. OpenAPI に存在しない余剰 optional フィールドを定義した場合
    defineApiSchema<SampleContract>()(
      // @ts-expect-error extra_field は契約に存在しない
      z.object({
        id: z.string(),
        nullable_text: z.string().nullable(),
        optional_nullable: z.string().nullable().optional(),
        kind: z.enum(["a", "b"]),
        extra_field: z.string().optional(),
      }),
    );

    expect(true).toBe(true);
  });
});
