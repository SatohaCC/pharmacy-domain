import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { RetentionExportContainer } from "./RetentionExportContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/tenant/retention-exports",
}));

const tenantAuthUser = {
  id: "user-1",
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

describe("RetentionExportContainer（一覧エラー表示）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("一覧取得がエラーを返した際にアラート表示される", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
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
      return Response.json(
        {
          code: "REQUEST_DENIED",
          title: "手続きが拒否されました",
          reassurance: "データは変更されていません。",
          reason: "指定した条件では操作できません。",
          how_to_fix: "法人と対象店舗を確認してください。",
          way_out: "必要に応じて法人管理者に確認してください。",
          actions: [{ action_type: "go_back", label: "ホームへ戻る" }],
        },
        { status: 409 },
      );
    });

    render(
      <QueryProvider>
        <RetentionExportContainer scope="tenant" />
      </QueryProvider>,
    );

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("手続きが拒否されました");
    expect(alert).toHaveTextContent("指定した条件では操作できません。");
    expect(alert).toHaveTextContent("法人と対象店舗を確認してください。");
    expect(screen.getByRole("button", { name: "ホームへ戻る" })).toBeVisible();
  });
});
