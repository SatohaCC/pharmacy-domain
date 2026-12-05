import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  type ApiJsonResponse,
  apiFetchJson,
  apiFetchVoid,
  apiRequest,
  buildRequestUrl,
} from "./apiClient";
import type { components } from "./schema";

describe("apiFetchJson", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("正常な JSON レスポンスを parse 結果として返す", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "ok" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const result = await apiFetchJson("/api/sample", {
      parse: (data) => data as { status: string },
    });

    expect(result).toEqual({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/sample",
      expect.objectContaining({ method: "GET", cache: "no-store" }),
    );
    const sentHeaders = new Headers(fetchMock.mock.calls[0]?.[1]?.headers);
    expect(sentHeaders.has("X-Requested-With")).toBe(false);
  });

  it("状態変更メソッドには CSRF ヘッダーを自動付与し、安全メソッドには付与しない", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () => new Response(JSON.stringify({ ok: true }), { status: 200 }));

    for (const method of ["post", "PUT", "patch", "DELETE"]) {
      await apiFetchJson("/api/sample", {
        method,
        parse: (data) => data as { ok: boolean },
      });
    }
    for (const method of ["get", "HEAD", "options"]) {
      await apiFetchJson("/api/sample", {
        method,
        parse: (data) => data as { ok: boolean },
      });
    }

    const expectedMethods = ["POST", "PUT", "PATCH", "DELETE", "GET", "HEAD", "OPTIONS"];
    expect(fetchMock).toHaveBeenCalledTimes(expectedMethods.length);
    for (let i = 0; i < 4; i += 1) {
      expect(fetchMock.mock.calls[i]?.[1]?.method).toBe(expectedMethods[i]);
      const headers = new Headers(fetchMock.mock.calls[i]?.[1]?.headers);
      expect(headers.get("X-Requested-With")).toBe("XMLHttpRequest");
    }
    for (let i = 4; i < expectedMethods.length; i += 1) {
      expect(fetchMock.mock.calls[i]?.[1]?.method).toBe(expectedMethods[i]);
      const headers = new Headers(fetchMock.mock.calls[i]?.[1]?.headers);
      expect(headers.has("X-Requested-With")).toBe(false);
    }
  });

  it("呼び出し元が X-Requested-With を明示指定した場合は上書きしない", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));

    await apiFetchJson("/api/sample", {
      method: "POST",
      headers: { "x-requested-with": "CustomClient" },
      parse: (data) => data as { ok: boolean },
    });

    const headers = new Headers(fetchMock.mock.calls[0]?.[1]?.headers);
    expect(headers.get("X-Requested-With")).toBe("CustomClient");
  });

  it("従来の HTTP エラー（code なし）時はステータス付きの ApiError を投げる", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "unavailable" }), {
        status: 503,
        headers: { "X-Request-ID": "req-503" },
      }),
    );

    const promise = apiFetchJson("/api/sample", { parse: (data) => data });

    await expect(promise).rejects.toBeInstanceOf(ApiError);
    await expect(promise).rejects.toMatchObject({
      message: "HTTP 503",
      status: 503,
      code: "HTTP_ERROR",
      errorCode: null,
      detail: "unavailable",
      requestId: "req-503",
    });
  });

  it("Backend の共通 ErrorResponse（code/detail/errors）と X-Request-ID を保持する", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          code: "VALIDATION_ERROR",
          detail: "入力内容に誤りがあります",
          errors: [{ loc: ["body", "name"], msg: "Field required", type: "missing" }],
        }),
        {
          status: 422,
          headers: {
            "Content-Type": "application/json",
            "X-Request-ID": "req-422-trace",
          },
        },
      ),
    );

    const promise = apiFetchJson("/api/sample", { parse: (data) => data });

    await expect(promise).rejects.toMatchObject({
      message: "入力内容に誤りがあります",
      status: 422,
      code: "HTTP_ERROR",
      errorCode: "VALIDATION_ERROR",
      detail: "入力内容に誤りがあります",
      requestId: "req-422-trace",
      errors: [{ loc: ["body", "name"], msg: "Field required", type: "missing" }],
      userFacing: null,
    });
  });

  it("5要素 ErrorResponse を userFacing としてパースし、不正な action_type や非スカラー details を安全に除外する", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          code: "FORBIDDEN_SEPARATOR_IN_INSURANCE_ID",
          title: "保険資格を登録できませんでした",
          reassurance: "既存のデータは変更されていません。",
          reason: "記号・番号に空白が含まれています。",
          how_to_fix: "空白を取り除いて再度入力してください。",
          way_out: "サポート窓口へお問い合わせください。",
          actions: [
            { label: "入力を修正する", action_type: "fix_input" },
            { label: "未知アクション", action_type: "unknown_action" },
          ],
          details: {
            field: "insurance_number",
            nested: { secret: "ignored" },
          },
        }),
        {
          status: 422,
          headers: {
            "Content-Type": "application/json",
            "X-Request-ID": "req-five-elements",
          },
        },
      ),
    );

    const promise = apiFetchJson("/api/sample", { parse: (data) => data });

    await expect(promise).rejects.toMatchObject({
      message: "記号・番号に空白が含まれています。",
      status: 422,
      code: "HTTP_ERROR",
      errorCode: "FORBIDDEN_SEPARATOR_IN_INSURANCE_ID",
      detail: "記号・番号に空白が含まれています。",
      requestId: "req-five-elements",
      userFacing: {
        title: "保険資格を登録できませんでした",
        reassurance: "既存のデータは変更されていません。",
        reason: "記号・番号に空白が含まれています。",
        how_to_fix: "空白を取り除いて再度入力してください。",
        way_out: "サポート窓口へお問い合わせください。",
        actions: [{ label: "入力を修正する", action_type: "fix_input" }],
        details: { field: "insurance_number" },
      },
    });
  });

  it("JSON パースに失敗した場合や 204 空応答の場合は INVALID_RESPONSE を投げる", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response("not-json", { status: 200, headers: { "X-Request-ID": "req-bad-json" } }),
      )
      .mockResolvedValueOnce(
        new Response(null, { status: 204, headers: { "X-Request-ID": "req-empty" } }),
      );

    await expect(apiFetchJson("/api/sample", { parse: (data) => data })).rejects.toMatchObject({
      message: "Invalid JSON response",
      status: 200,
      code: "INVALID_RESPONSE",
      requestId: "req-bad-json",
    });

    await expect(apiFetchJson("/api/sample", { parse: (data) => data })).rejects.toMatchObject({
      message: "Invalid JSON response",
      status: 204,
      code: "INVALID_RESPONSE",
      requestId: "req-empty",
    });
  });

  it("parse が投げた ApiError に HTTP ステータスと X-Request-ID を補完する", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "ng" }), {
        status: 200,
        headers: {
          "Content-Type": "application/json",
          "X-Request-ID": "req-parse-fail",
        },
      }),
    );

    const promise = apiFetchJson("/api/sample", {
      parse: () => {
        throw new ApiError("Invalid payload", { code: "INVALID_RESPONSE" });
      },
    });

    await expect(promise).rejects.toMatchObject({
      message: "Invalid payload",
      status: 200,
      code: "INVALID_RESPONSE",
      requestId: "req-parse-fail",
    });
  });
});

describe("apiFetchVoid", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("204 No Content 応答をエラーなく処理できる", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(null, { status: 204 }));

    await expect(apiFetchVoid("/api/items/1", { method: "DELETE" })).resolves.toBeUndefined();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/items/1",
      expect.objectContaining({ method: "DELETE", cache: "no-store" }),
    );
    const headers = new Headers(fetchMock.mock.calls[0]?.[1]?.headers);
    expect(headers.get("X-Requested-With")).toBe("XMLHttpRequest");
  });

  it("エラー応答時は Backend 構造化エラーと X-Request-ID を含む ApiError を投げる", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ code: "NOT_FOUND", detail: "対象が見つかりません" }), {
        status: 404,
        headers: { "X-Request-ID": "req-404" },
      }),
    );

    await expect(apiFetchVoid("/api/items/1", { method: "DELETE" })).rejects.toMatchObject({
      message: "対象が見つかりません",
      status: 404,
      code: "HTTP_ERROR",
      errorCode: "NOT_FOUND",
      requestId: "req-404",
    });
  });
});

describe("apiRequest", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("OpenAPI paths の型に従って API を呼び出せる", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "ok", service: "template-backend" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const data = await apiRequest("/api/health", {
      method: "get",
      parse: (raw) => raw as { status: "ok"; service: string },
    });

    expect(data).toEqual({ status: "ok", service: "template-backend" });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/health",
      expect.objectContaining({ method: "GET" }),
    );
    const headers = new Headers(fetchMock.mock.calls[0]?.[1]?.headers);
    expect(headers.has("X-Requested-With")).toBe(false);
  });

  it("任意・必須クエリパラメータを OpenAPI 型に従って URL へシリアライズする", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () => new Response(JSON.stringify([]), { status: 200 }));

    await apiRequest("/api/corporations", {
      method: "get",
      query: { q: "hikari", status: null, usage_status: "active" },
      parse: (raw) => raw as ApiJsonResponse<"/api/corporations", "get">,
    });
    await apiRequest("/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments", {
      method: "get",
      params: { corporation_id: "corp-1", staff_id: "staff-1" },
      query: { as_of: "2026-12-05" },
      parse: (raw) =>
        raw as ApiJsonResponse<
          "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments",
          "get"
        >,
    });

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "/api/corporations?q=hikari&usage_status=active",
      expect.objectContaining({ method: "GET" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "/api/vendor/corporations/corp-1/staff/staff-1/assignments?as_of=2026-12-05",
      expect.objectContaining({ method: "GET" }),
    );
  });

  it("buildRequestUrl が配列クエリの繰り返しキー展開と空・null 除外を正しく処理する", () => {
    expect(
      buildRequestUrl("/api/items", undefined, undefined, {
        tag: ["a", null, undefined, 0, false, "b"],
        empty: [],
        omitted: null,
      }),
    ).toBe("/api/items?tag=a&tag=0&tag=false&tag=b");

    expect(
      buildRequestUrl("/api/items", undefined, undefined, {
        empty: [],
        onlyNulls: [null, undefined],
        skipped: undefined,
      }),
    ).toBe("/api/items");
  });

  it("apiRequest の状態変更メソッドでは CSRF ヘッダーを自動付与する", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(null, { status: 204 }));

    await apiRequest("/api/auth/logout", {
      method: "post",
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/auth/logout",
      expect.objectContaining({ method: "POST" }),
    );
    const headers = new Headers(fetchMock.mock.calls[0]?.[1]?.headers);
    expect(headers.get("X-Requested-With")).toBe("XMLHttpRequest");
  });

  it("パスパラメータ付き OpenAPI パスを展開・URL エンコードして呼び出せる", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ id: "corp/1 2" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await apiRequest("/api/corporations/{corporation_id}", {
      method: "get",
      params: { corporation_id: "corp/1 2" },
      parse: (raw) => raw as components["schemas"]["CorporationResponse"],
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/corporations/corp%2F1%202",
      expect.objectContaining({ method: "GET", cache: "no-store" }),
    );
  });

  it("存在しないパス・未定義メソッド・パス/クエリパラメータ不整合を型レベルで検知できる", () => {
    const verifyTypeConstraints = () => {
      // @ts-expect-error OpenAPI schema に存在しないパスは許可しない
      void apiRequest("/api/non-existent", { method: "get", parse: (raw) => raw });
      // @ts-expect-error /api/health に定義されていない HTTP メソッドは許可しない
      void apiRequest("/api/health", { method: "post", parse: (raw) => raw });
      // @ts-expect-error {corporation_id} パラメータが必須のパスで params 欠落は許可しない
      void apiRequest("/api/corporations/{corporation_id}", {
        method: "get",
        parse: (raw) => raw as components["schemas"]["CorporationResponse"],
      });
      // @ts-expect-error パスパラメータのないパスで params 指定は許可しない
      void apiRequest("/api/health", { method: "get", params: { id: "1" }, parse: (raw) => raw });
      void apiRequest("/api/health", {
        method: "get",
        // @ts-expect-error クエリパラメータ未定義のパスで query 指定は許可しない
        query: { check: true },
        parse: (raw) => raw as { status: "ok"; service: string },
      });

      // 任意クエリのみのパスでは query の省略・有効キー指定の両方を許可する
      void apiRequest("/api/corporations", {
        method: "get",
        parse: (raw) => raw as ApiJsonResponse<"/api/corporations", "get">,
      });
      void apiRequest("/api/corporations", {
        method: "get",
        query: { q: "薬局", status: "active" },
        parse: (raw) => raw as ApiJsonResponse<"/api/corporations", "get">,
      });
      void apiRequest("/api/corporations", {
        method: "get",
        // @ts-expect-error 任意クエリ対象でも未定義のクエリキーは許可しない
        query: { unknown_key: "x" },
        parse: (raw) => raw as ApiJsonResponse<"/api/corporations", "get">,
      });
      void apiRequest("/api/corporations", {
        method: "get",
        // @ts-expect-error OpenAPI 列挙型に存在しないクエリ値は許可しない
        query: { status: "invalid_status" },
        parse: (raw) => raw as ApiJsonResponse<"/api/corporations", "get">,
      });

      // 必須クエリありのパスでは正しい query 指定を許可し、省略・欠落・型不一致を拒否する
      type VendorAssignmentsRes = ApiJsonResponse<
        "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments",
        "get"
      >;
      void apiRequest("/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments", {
        method: "get",
        params: { corporation_id: "corp-1", staff_id: "staff-1" },
        query: { as_of: "2026-12-05" },
        parse: (raw) => raw as VendorAssignmentsRes,
      });
      // @ts-expect-error 必須クエリ (as_of) があるパスで query 自体の省略は許可しない
      void apiRequest("/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments", {
        method: "get",
        params: { corporation_id: "corp-1", staff_id: "staff-1" },
        parse: (raw) => raw as VendorAssignmentsRes,
      });
      void apiRequest("/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments", {
        method: "get",
        params: { corporation_id: "corp-1", staff_id: "staff-1" },
        // @ts-expect-error 必須クエリキー as_of の欠落は許可しない
        query: {},
        parse: (raw) => raw as VendorAssignmentsRes,
      });
      void apiRequest("/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments", {
        method: "get",
        params: { corporation_id: "corp-1", staff_id: "staff-1" },
        // @ts-expect-error 必須クエリキー as_of の型不一致は許可しない
        query: { as_of: 20261205 },
        parse: (raw) => raw as VendorAssignmentsRes,
      });
      void apiRequest("/api/tenant/staff/{staff_id}/appointments/assessment", {
        method: "get",
        params: { staff_id: "staff-1" },
        query: {
          as_of: "2026-12-05",
          notification_status: "notified",
          store_id: "store-1",
        },
        parse: (raw) => raw as components["schemas"]["ManagingPharmacistAssessment"],
      });
      void apiRequest("/api/tenant/staff/{staff_id}/appointments/assessment", {
        method: "get",
        params: { staff_id: "staff-1" },
        // @ts-expect-error 複数必須クエリのうち store_id が欠落している場合は許可しない
        query: {
          as_of: "2026-12-05",
          notification_status: "notified",
        },
        parse: (raw) => raw as components["schemas"]["ManagingPharmacistAssessment"],
      });
      void apiRequest("/api/tenant/staff/{staff_id}/appointments/assessment", {
        method: "get",
        params: { staff_id: "staff-1" },
        query: {
          as_of: "2026-12-05",
          // @ts-expect-error notification_status の列挙型外リテラルは許可しない
          notification_status: "invalid",
          store_id: "store-1",
        },
        parse: (raw) => raw as components["schemas"]["ManagingPharmacistAssessment"],
      });
    };

    expect(typeof verifyTypeConstraints).toBe("function");
  });
});
