import { afterEach, describe, expect, it, vi } from "vitest";
import type { ApiJsonResponse } from "./apiClient";
import {
  buildBackendUrl,
  pickForwardHeaders,
  resolveBackendOrigin,
  serverApiRequest,
} from "./serverApiClient";

describe("resolveBackendOrigin", () => {
  it("BACKEND_URL が設定されていれば末尾スラッシュを除いて返す", () => {
    expect(resolveBackendOrigin({ BACKEND_URL: "https://api.example.com/" })).toBe(
      "https://api.example.com",
    );
  });

  it("非本番環境で BACKEND_URL 未設定なら開発デフォルト URL を返す", () => {
    expect(resolveBackendOrigin({ NODE_ENV: "development" })).toBe("http://127.0.0.1:8000");
  });

  it("本番環境で BACKEND_URL 未設定時は VERCEL_URL を使い、それも無ければエラーを投げる", () => {
    expect(resolveBackendOrigin({ NODE_ENV: "production", VERCEL_URL: "app.vercel.app/" })).toBe(
      "https://app.vercel.app",
    );
    expect(() => resolveBackendOrigin({ NODE_ENV: "production" })).toThrow(
      "BACKEND_URL が未設定のためサーバー側から Backend API を呼び出せません。",
    );
  });
});

describe("buildBackendUrl", () => {
  it("ベースオリジンとパスを安全に結合する", () => {
    expect(buildBackendUrl("api/health", { baseOrigin: "http://127.0.0.1:8000/" })).toBe(
      "http://127.0.0.1:8000/api/health",
    );
  });
});

describe("pickForwardHeaders", () => {
  it("許可リストのヘッダーのみ抽出し、追加ヘッダーで上書きできる", () => {
    const result = pickForwardHeaders(
      {
        "X-Request-ID": "req-abc",
        Cookie: "session=xyz",
        Host: "evil.example.com",
        "Content-Length": "999",
      },
      { "X-Request-ID": "req-override", "X-Custom": "1" },
    );

    expect(result.get("x-request-id")).toBe("req-override");
    expect(result.get("cookie")).toBe("session=xyz");
    expect(result.get("x-custom")).toBe("1");
    expect(result.has("host")).toBe(false);
    expect(result.has("content-length")).toBe(false);
  });
});

describe("serverApiRequest", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("解決したオリジンと許可済みヘッダーで Backend API を呼び出す", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "ok", service: "template-backend" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const data = await serverApiRequest("/api/health", {
      method: "get",
      env: { BACKEND_URL: "http://127.0.0.1:8000/" },
      incomingHeaders: {
        "x-request-id": "req-rsc-1",
        host: "localhost:3000",
      },
      parse: (raw) => raw as { status: "ok"; service: string },
    });

    expect(data).toEqual({ status: "ok", service: "template-backend" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [call] = fetchMock.mock.calls;
    if (!call) throw new Error("fetch が呼ばれていません");
    const [url, init] = call;
    expect(url).toBe("http://127.0.0.1:8000/api/health");
    const sentHeaders = new Headers(init?.headers);
    expect(sentHeaders.get("x-request-id")).toBe("req-rsc-1");
    expect(sentHeaders.has("host")).toBe(false);
    expect(sentHeaders.has("x-requested-with")).toBe(false);
  });

  it("状態変更メソッドでは CSRF ヘッダーを自動付与し、明示指定時は上書きしない", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () => new Response(null, { status: 204 }));

    await serverApiRequest("/api/auth/logout", {
      method: "post",
      baseOrigin: "http://127.0.0.1:8000",
    });
    await serverApiRequest("/api/auth/logout", {
      method: "post",
      baseOrigin: "http://127.0.0.1:8000",
      headers: { "X-Requested-With": "CustomServerClient" },
    });

    const firstHeaders = new Headers(fetchMock.mock.calls[0]?.[1]?.headers);
    const secondHeaders = new Headers(fetchMock.mock.calls[1]?.[1]?.headers);
    expect(firstHeaders.get("X-Requested-With")).toBe("XMLHttpRequest");
    expect(secondHeaders.get("X-Requested-With")).toBe("CustomServerClient");
  });

  it("ServerApiRequestOptions でも OpenAPI のクエリ必須・未定義制約が維持される", () => {
    type VendorAssignmentsRes = ApiJsonResponse<
      "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments",
      "get"
    >;
    const verifyTypeConstraints = () => {
      void serverApiRequest(
        "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments",
        // @ts-expect-error 必須クエリ (as_of) 欠落は serverApiRequest でも許可しない
        {
          method: "get",
          params: { corporation_id: "corp-1", staff_id: "staff-1" },
          parse: (raw) => raw as VendorAssignmentsRes,
        },
      );
      void serverApiRequest("/api/health", {
        method: "get",
        // @ts-expect-error クエリ未定義エンドポイントへの query 指定は許可しない
        query: { check: true },
        parse: (raw) => raw as { status: "ok"; service: string },
      });
    };

    expect(typeof verifyTypeConstraints).toBe("function");
  });
});
