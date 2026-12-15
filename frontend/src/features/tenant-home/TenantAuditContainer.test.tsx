import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { TenantAuditContainer } from "./TenantAuditContainer";

const replaceMock = vi.fn();
const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: pushMock,
  }),
}));

const baseTenantAdmin = {
  id: "user-admin-1",
  email: null,
  login_id: "admin",
  display_name: "法人 管理者",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: ["tenant_admin"],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

describe("TenantAuditContainer（Issue #525）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
    pushMock.mockReset();
  });

  it("AC-01: must_change_password=true のとき /change-password?next=%2Ftenant%2Faudit へリダイレクトする", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantAdmin, must_change_password: true });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantAuditContainer />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/change-password?next=%2Ftenant%2Faudit");
    });
  });

  it("AC-02: ログアウト失敗時に Unhandled Rejection にならず、ログアウト中は /login への競合リダイレクトが走らない", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(baseTenantAdmin);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "corporation_admin",
          is_corporation_admin: true,
          is_corporation_viewer: false,
          stores: [],
          recommended_route: "/tenant",
          empty_state_kind: "corporation_admin_empty",
        });
      }
      if (url.includes("/api/tenant/audit/logs")) {
        return Response.json({ items: [], total: 0 });
      }
      if (url.includes("/api/tenant/delegated-support-sessions")) {
        return Response.json({ items: [], total: 0 });
      }
      if (url.endsWith("/api/auth/logout") && method === "POST") {
        return Response.json(
          { error: { code: "INTERNAL_ERROR", message: "ログアウト失敗" } },
          { status: 500 },
        );
      }
      return Response.json({ items: [] });
    });

    render(
      <QueryProvider>
        <TenantAuditContainer />
      </QueryProvider>,
    );

    const logoutButton = await screen.findByRole("button", { name: "ログアウト" });
    await user.click(logoutButton);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "ログアウト" })).toBeEnabled();
    });
    expect(replaceMock).not.toHaveBeenCalledWith("/login");
  });

  it("AC-02: ログアウト処理が進行中（pending）の間は /login への競合リダイレクトが走らない", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(baseTenantAdmin);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "corporation_admin",
          is_corporation_admin: true,
          is_corporation_viewer: false,
          stores: [],
          recommended_route: "/tenant",
          empty_state_kind: "corporation_admin_empty",
        });
      }
      if (url.includes("/api/tenant/audit/logs")) {
        return Response.json({ items: [], total: 0 });
      }
      if (url.includes("/api/tenant/delegated-support-sessions")) {
        return Response.json({ items: [], total: 0 });
      }
      if (url.endsWith("/api/auth/logout") && method === "POST") {
        return new Promise(() => {});
      }
      return Response.json({ items: [] });
    });

    render(
      <QueryProvider>
        <TenantAuditContainer />
      </QueryProvider>,
    );

    const logoutButton = await screen.findByRole("button", { name: "ログアウト" });
    await user.click(logoutButton);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "ログアウト中…" })).toBeDisabled();
    });
    expect(replaceMock).not.toHaveBeenCalled();
  });
});
