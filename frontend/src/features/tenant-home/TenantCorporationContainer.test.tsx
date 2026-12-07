import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { TenantCorporationContainer } from "./TenantCorporationContainer";

const replaceMock = vi.fn();
const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: pushMock,
  }),
}));

const baseTenantUser = {
  id: "user-1",
  email: null,
  login_id: "corp-user-01",
  display_name: "法人 太郎",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: ["tenant_admin"],
  status: "active" as const,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

describe("TenantCorporationContainer", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
    pushMock.mockReset();
  });

  it("法人管理者・法人一般者は自法人の基本情報と法人間関係を閲覧専用で確認できる", async () => {
    for (const [role, adminTier] of [
      ["tenant_admin", "corporation_admin"],
      ["tenant_viewer", "corporation_viewer"],
    ] as const) {
      vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
        const url =
          typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
        if (url.endsWith("/api/auth/me")) {
          return Response.json({ ...baseTenantUser, roles: [role] });
        }
        if (url.endsWith("/api/tenant/stores")) {
          return Response.json({
            admin_tier: adminTier,
            is_corporation_admin: adminTier === "corporation_admin",
            is_corporation_viewer: adminTier === "corporation_viewer",
            stores: [],
            recommended_route: "/tenant",
            empty_state_kind: "corporation_admin_empty",
          });
        }
        if (url.endsWith("/api/tenant/corporation")) {
          return Response.json({
            id: "corp-a",
            corporation_key: "SAKR01",
            category: "corporation",
            name: "自法人さくら薬局",
            corporate_number: "1234567890123",
            address: "東京都渋谷区1-1",
            status: "active",
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
            usage_status: "active",
            representative_name: "さくら代表",
          });
        }
        if (url.endsWith("/api/tenant/corporation/relations")) {
          return Response.json({
            items: [
              {
                id: "rel-1",
                source_corporation_id: "corp-parent",
                source_corporation_name: "親法人グループ本社",
                target_corporation_id: "corp-a",
                target_corporation_name: "自法人さくら薬局",
                relation_type: "parent_child",
                valid_from: "2026-01-01",
                valid_to: null,
                evidence: "グループ資本契約",
                recorded_at: "2026-12-01T00:00:00Z",
              },
            ],
            total: 1,
          });
        }
        return Response.json({});
      });

      const view = render(
        <QueryProvider>
          <TenantCorporationContainer />
        </QueryProvider>,
      );

      expect(await screen.findByText("自法人さくら薬局")).toBeVisible();
      expect(screen.getByText("SAKR01")).toBeVisible();
      expect(screen.getByText("1234567890123")).toBeVisible();
      expect(screen.getByText("親子関係")).toBeVisible();
      expect(screen.getByText(/親法人グループ本社 → 自法人さくら薬局（自法人）/)).toBeVisible();
      expect(screen.getByText("閲覧専用")).toBeVisible();
      expect(screen.queryByRole("button", { name: /保存|更新|登録|解散|合併/ })).toBeNull();
      view.unmount();
      vi.restoreAllMocks();
    }
  });

  it("店舗一般者は自法人情報 API を呼ばず閲覧権限エラーを表示する", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, roles: [] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "store_user",
          is_corporation_admin: false,
          is_corporation_viewer: false,
          stores: [],
          recommended_route: "/tenant",
          empty_state_kind: "store_user_no_stores",
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantCorporationContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("閲覧権限がありません")).toBeVisible();
    const calledUrls = fetchSpy.mock.calls.map(([input]) =>
      typeof input === "string" ? input : input instanceof URL ? input.href : input.url,
    );
    expect(calledUrls.some((u) => u.includes("/api/tenant/corporation"))).toBe(false);
  });
});
