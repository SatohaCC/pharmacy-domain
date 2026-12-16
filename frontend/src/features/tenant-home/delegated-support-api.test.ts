import { afterEach, describe, expect, it, vi } from "vitest";
import {
  approveDelegatedSupportSession,
  authorizeDelegatedSupportUse,
  endDelegatedSupportSession,
  fetchDelegatedSupportSessions,
  requestDelegatedSupportSession,
  revokeDelegatedSupportSession,
  startDelegatedSupportSession,
} from "./api";

const sampleSession = {
  id: "dss-1",
  tenant_id: "corp-a",
  vendor_user_id: "vendor-1",
  vendor_display_name: "保守担当",
  requested_by: "admin-1",
  reason: "障害調査のため表示確認を代行する",
  allowed_operations: ["read", "search"],
  store_id: null,
  store_name: null,
  status: "requested",
  valid_from: "2026-12-13T00:00:00+00:00",
  valid_to: "2026-12-13T02:00:00+00:00",
  requested_at: "2026-12-13T00:00:00+00:00",
  approved_by: null,
  approved_at: null,
  started_at: null,
  ended_at: null,
  ended_by: null,
  revoked_at: null,
  revoked_by: null,
};

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), { status });
}

describe("delegated-support api", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("一覧を取得する", async () => {
    const seen: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      seen.push(String(input));
      return jsonResponse([sampleSession]);
    });

    const result = await fetchDelegatedSupportSessions();

    expect(seen).toEqual(["/api/tenant/access/delegated-support-sessions?limit=100"]);
    expect(result).toHaveLength(1);
    expect(result[0]?.status).toBe("requested");
  });

  it("発行要求を正しい本文で送信する", async () => {
    const calls: Array<{ url: string; body: unknown }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({
        url: String(input),
        body: typeof init?.body === "string" ? JSON.parse(init.body) : null,
      });
      return jsonResponse(sampleSession, 201);
    });

    const result = await requestDelegatedSupportSession({
      vendor_user_id: "vendor-1",
      reason: "障害調査のため表示確認を代行する",
      allowed_operations: ["read", "search"],
      valid_from: "2026-12-13T00:00:00+00:00",
      valid_to: "2026-12-13T02:00:00+00:00",
    });

    expect(calls).toHaveLength(1);
    expect(calls[0]?.url).toBe("/api/tenant/access/delegated-support-sessions");
    expect(calls[0]?.body).toMatchObject({
      vendor_user_id: "vendor-1",
      allowed_operations: ["read", "search"],
    });
    expect(result.id).toBe("dss-1");
  });

  it("承認・開始・終了・取消を対応する経路へ送信する", async () => {
    const seen: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      seen.push(String(input));
      return jsonResponse({ ...sampleSession, status: "approved" });
    });

    await approveDelegatedSupportSession("dss-1");
    await startDelegatedSupportSession("dss-1");
    await endDelegatedSupportSession("dss-1");
    await revokeDelegatedSupportSession("dss-1");

    expect(seen).toEqual([
      "/api/tenant/access/delegated-support-sessions/dss-1/approve",
      "/api/tenant/access/delegated-support-sessions/dss-1/start",
      "/api/tenant/access/delegated-support-sessions/dss-1/end",
      "/api/tenant/access/delegated-support-sessions/dss-1/revoke",
    ]);
  });

  it("利用可否の確認結果を判定する", async () => {
    const calls: Array<{ url: string; body: unknown }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({
        url: String(input),
        body: typeof init?.body === "string" ? JSON.parse(init.body) : null,
      });
      return jsonResponse({
        session_id: "dss-1",
        allowed: true,
        status: "active",
        valid_from: "2026-12-13T00:00:00+00:00",
        valid_to: "2026-12-13T02:00:00+00:00",
      });
    });

    const result = await authorizeDelegatedSupportUse("dss-1", { operation: "read" });

    expect(calls[0]?.url).toBe("/api/tenant/access/delegated-support-sessions/dss-1/authorize-use");
    expect(calls[0]?.body).toMatchObject({ operation: "read" });
    expect(result.allowed).toBe(true);
  });

  it("store_id 指定時は送信本文に含め、null 時は送信しない", async () => {
    const calls: Array<{ url: string; body: Record<string, unknown> }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({
        url: String(input),
        body:
          typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {},
      });
      return jsonResponse({
        session_id: "dss-1",
        allowed: true,
        status: "active",
        valid_from: "2026-12-13T00:00:00+00:00",
        valid_to: "2026-12-13T02:00:00+00:00",
      });
    });

    await authorizeDelegatedSupportUse("dss-1", { operation: "read", store_id: "store-a" });
    await authorizeDelegatedSupportUse("dss-1", { operation: "read", store_id: null });

    expect(calls[0]?.body).toEqual({ operation: "read", store_id: "store-a" });
    expect(calls[1]?.body).toEqual({ operation: "read" });
  });
});
