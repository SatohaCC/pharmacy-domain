import { afterEach, describe, expect, it, vi } from "vitest";
import {
  fetchTerminalCertificates,
  issueTerminalCertificate,
  renewTerminalCertificate,
  revokeTerminalCertificate,
} from "./api";

const sampleCertificate = {
  id: "cert-1",
  tenant_id: "corp-a",
  terminal_label: "受付端末1",
  fingerprint: "a".repeat(64),
  serial: "00:11:22",
  issuer: null,
  subject: null,
  valid_from: "2026-06-15T00:00:00+00:00",
  valid_to: "2030-01-01T00:00:00+00:00",
  status: "active",
  issued_at: "2026-06-15T00:00:00+00:00",
  issued_by: "admin-1",
  revoked_at: null,
  revoked_by: null,
  revocation_reason: null,
  replaced_by_certificate_id: null,
  notes: null,
};

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), { status });
}

describe("terminal-certificates api", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("法人スコープの一覧を取得する", async () => {
    const seen: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      seen.push(String(input));
      return jsonResponse({ items: [sampleCertificate], total: 1 });
    });

    const result = await fetchTerminalCertificates("tenant", "corp-a");

    expect(seen).toEqual(["/api/tenant/terminal-certificates"]);
    expect(result.total).toBe(1);
    expect(result.items[0]?.terminal_label).toBe("受付端末1");
  });

  it("ベンダースコープの一覧は法人IDをクエリに付与する", async () => {
    const seen: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      seen.push(String(input));
      return jsonResponse({ items: [], total: 0 });
    });

    const result = await fetchTerminalCertificates("vendor", "corp-a");

    expect(seen).toEqual(["/api/vendor/terminal-certificates?tenant_id=corp-a"]);
    expect(result.total).toBe(0);
  });

  it("発行・更新・失効の各操作を正しい経路と本文で送信する", async () => {
    const calls: Array<{ url: string; method: string; body: unknown }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const rawBody = init?.body;
      calls.push({
        url: String(input),
        method: String(init?.method ?? "GET").toUpperCase(),
        body: typeof rawBody === "string" ? JSON.parse(rawBody) : null,
      });
      return jsonResponse(sampleCertificate, 201);
    });

    await issueTerminalCertificate(
      "vendor",
      {
        terminal_label: "受付端末1",
        fingerprint: "a".repeat(64),
        serial: "00:11:22",
        valid_to: "2030-01-01T00:00:00+09:00",
      },
      "corp-a",
    );
    await renewTerminalCertificate("tenant", "cert-1", {
      fingerprint: "b".repeat(64),
      serial: "00:11:33",
      valid_to: "2031-01-01T00:00:00+09:00",
    });
    await revokeTerminalCertificate("tenant", "cert-1", "端末紛失");

    expect(calls[0]?.url).toBe("/api/vendor/terminal-certificates");
    expect(calls[0]?.method).toBe("POST");
    expect(calls[0]?.body).toMatchObject({ tenant_id: "corp-a", terminal_label: "受付端末1" });
    expect(calls[1]?.url).toBe("/api/tenant/terminal-certificates/cert-1/renew");
    expect(calls[1]?.body).toMatchObject({ fingerprint: "b".repeat(64) });
    expect(calls[2]?.url).toBe("/api/tenant/terminal-certificates/cert-1/revoke");
    expect(calls[2]?.body).toEqual({ reason: "端末紛失" });
  });

  it("失効理由の省略時は空の本文を送信する", async () => {
    let body: unknown = null;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
      body = typeof init?.body === "string" ? JSON.parse(init.body) : null;
      return jsonResponse(sampleCertificate);
    });

    await revokeTerminalCertificate("vendor", "cert-1", null);

    expect(body).toEqual({});
  });
});
