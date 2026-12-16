import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import type { DelegatedSupportSession } from "./api";
import { DelegatedSupportSessionCard } from "./DelegatedSupportSessionCard";

function makeSession(overrides: Partial<DelegatedSupportSession> = {}): DelegatedSupportSession {
  return {
    id: "dss-1",
    tenant_id: "corp-a",
    vendor_user_id: "vendor-1",
    vendor_display_name: "保守担当",
    requested_by: "admin-1",
    reason: "障害調査のため表示確認を代行する",
    allowed_operations: ["read", "search"],
    store_id: null,
    store_name: null,
    status: "active",
    valid_from: "2026-12-13T00:00:00+00:00",
    valid_to: "2026-12-13T02:00:00+00:00",
    requested_at: "2026-12-13T00:00:00+00:00",
    approved_by: "admin-1",
    approved_at: "2026-12-13T00:05:00+00:00",
    started_at: "2026-12-13T00:10:00+00:00",
    ended_at: null,
    ended_by: null,
    revoked_at: null,
    revoked_by: null,
    ...overrides,
  };
}

describe("DelegatedSupportSessionCard（Issue #553）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("AC-01 / AC-03: 店舗限定セッションでは session.store_id を送信して利用可否判定が成功する", async () => {
    const user = userEvent.setup();
    const sentBodies: Array<Record<string, unknown>> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/tenant/access/delegated-support-sessions/dss-scoped/authorize-use")) {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        sentBodies.push(body);
        if (body.store_id === "store-a" && body.operation === "read") {
          return Response.json({
            session_id: "dss-scoped",
            allowed: true,
            status: "active",
            valid_from: "2026-12-13T00:00:00+00:00",
            valid_to: "2026-12-13T02:00:00+00:00",
          });
        }
        return Response.json(
          {
            error: {
              code: "VALIDATION_ERROR",
              message: "店舗限定セッションでは対象店舗IDの指定が必要です。",
            },
          },
          { status: 422 },
        );
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <DelegatedSupportSessionCard
          session={makeSession({
            id: "dss-scoped",
            store_id: "store-a",
            store_name: "本店",
          })}
          canManage={true}
          onChanged={vi.fn(async () => {})}
        />
      </QueryProvider>,
    );

    await user.click(screen.getByRole("button", { name: "利用可否を確認する" }));

    await waitFor(() => {
      expect(screen.getByText("利用できます（実行中）。")).toBeVisible();
    });
    expect(sentBodies).toEqual([{ operation: "read", store_id: "store-a" }]);
  });

  it("AC-02: 法人全体セッション（store_id なし）では store_id を送らず成功する", async () => {
    const user = userEvent.setup();
    const sentBodies: Array<Record<string, unknown>> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/tenant/access/delegated-support-sessions/dss-wide/authorize-use")) {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        sentBodies.push(body);
        if (!("store_id" in body) && body.operation === "read") {
          return Response.json({
            session_id: "dss-wide",
            allowed: true,
            status: "active",
            valid_from: "2026-12-13T00:00:00+00:00",
            valid_to: "2026-12-13T02:00:00+00:00",
          });
        }
        return Response.json(
          { error: { code: "VALIDATION_ERROR", message: "不要な店舗IDが指定されました。" } },
          { status: 422 },
        );
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <DelegatedSupportSessionCard
          session={makeSession({ id: "dss-wide", store_id: null, store_name: null })}
          canManage={true}
          onChanged={vi.fn(async () => {})}
        />
      </QueryProvider>,
    );

    await user.click(screen.getByRole("button", { name: "利用可否を確認する" }));

    await waitFor(() => {
      expect(screen.getByText("利用できます（実行中）。")).toBeVisible();
    });
    expect(sentBodies).toEqual([{ operation: "read" }]);
  });

  it("利用可否確認が 422 で拒否された場合はエラーを表示しボタンを再度有効化する", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => {
      return Response.json(
        {
          error: {
            code: "VALIDATION_ERROR",
            message: "店舗限定セッションでは対象店舗IDの指定が必要です。",
          },
        },
        { status: 422 },
      );
    });

    render(
      <QueryProvider>
        <DelegatedSupportSessionCard
          session={makeSession({
            id: "dss-scoped",
            store_id: "store-a",
            store_name: "本店",
          })}
          canManage={true}
          onChanged={vi.fn(async () => {})}
        />
      </QueryProvider>,
    );

    const button = screen.getByRole("button", { name: "利用可否を確認する" });
    await user.click(button);

    await waitFor(() => {
      expect(screen.getByText(/利用できません:/)).toBeVisible();
    });
    expect(screen.getByRole("button", { name: "利用可否を確認する" })).toBeEnabled();
  });
});
