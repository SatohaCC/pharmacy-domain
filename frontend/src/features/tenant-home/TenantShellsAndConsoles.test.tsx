import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchMyAccess } from "@/features/staff/api";
import { StaffWorkspace } from "@/features/staff/StaffWorkspace";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { TenantHomeContainer } from "./TenantHomeContainer";
import { TenantManageStoreDetailContainer } from "./TenantManageStoreDetailContainer";
import { TenantManageStoresContainer } from "./TenantManageStoresContainer";
import { TenantStoreDetailContainer } from "./TenantStoreDetailContainer";

const replaceMock = vi.fn();
const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: pushMock,
  }),
  useSearchParams: () => new URLSearchParams(),
}));

const baseUser = {
  id: "user-1",
  email: null,
  login_id: "user-001",
  display_name: "テスト ユーザー",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: [],
  status: "active" as const,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

function StoreAccessQueryProbe() {
  const access = useAppQuery({
    queryKey: ["auth", "access", "me", baseUser.id],
    queryFn: ({ signal }) => fetchMyAccess(signal),
    enabled: false,
  });
  return access.data ? <p>アクセス情報を取得済み</p> : null;
}

describe("TC-14 / TC-16: 管理シェル・業務シェル切替と法人一般者・店舗管理者制御", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
    pushMock.mockReset();
  });

  it.each([
    {
      mode: "full",
      storeAdmin: false,
      grant: "none",
      hasStaff: true,
      canManage: false,
      canEdit: false,
      canTrain: true,
    },
    {
      mode: "full",
      storeAdmin: true,
      grant: "today",
      hasStaff: true,
      canManage: true,
      canEdit: true,
      canTrain: true,
    },
    {
      mode: "read_only",
      storeAdmin: true,
      grant: "today",
      hasStaff: true,
      canManage: false,
      canEdit: false,
      canTrain: false,
    },
    {
      mode: "full",
      storeAdmin: false,
      grant: "future",
      hasStaff: false,
      canManage: false,
      canEdit: false,
      canTrain: false,
    },
    {
      mode: "full",
      storeAdmin: false,
      grant: "expired",
      hasStaff: true,
      canManage: false,
      canEdit: false,
      canTrain: true,
    },
  ])(
    "店舗業務アクションを権限と営業状態で出し分ける ($mode/$storeAdmin/$grant)",
    async ({ mode, storeAdmin, grant, hasStaff, canManage, canEdit, canTrain }) => {
      vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
        const url =
          typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
        const pathname = new URL(url, "http://localhost").pathname;
        switch (pathname) {
          case "/api/auth/me":
            return Response.json(baseUser);
          case "/api/tenant/stores/store-01":
            return Response.json({
              id: "store-01",
              name: "さくら店",
              business_status: mode === "read_only" ? "suspended" : "open",
              closed_store_view_enabled: mode === "read_only",
              access_mode: mode,
              can_edit: mode === "full",
              is_corporation_admin: false,
              is_corporation_viewer: false,
              is_store_admin: storeAdmin,
              permissions: storeAdmin
                ? ["medication_history_read", "store_settings_manage"]
                : ["medication_history_read"],
            });
          case "/api/tenant/access/me":
            return Response.json({
              user_id: baseUser.id,
              login_id: baseUser.login_id,
              staff_id: hasStaff ? "staff-1" : null,
              family_name: "山田",
              given_name: "花子",
              active: true,
              admin_tier: storeAdmin ? "store_admin" : "store_user",
              is_corporation_admin: false,
              is_corporation_viewer: false,
              managed_store_ids: [],
              managed_stores: [],
              job_title_id: null,
              job_title_name: null,
              permissions:
                grant !== "none"
                  ? [
                      {
                        id: "personal-permission",
                        operation: "personal_settings_manage",
                        target_scope: "self",
                        store_id: null,
                        store_name: null,
                        conditions: {},
                        valid_from:
                          grant === "today"
                            ? formatBusinessDateInTokyo()
                            : grant === "future"
                              ? "2999-01-01"
                              : null,
                        valid_to:
                          grant === "today"
                            ? formatBusinessDateInTokyo()
                            : grant === "expired"
                              ? "2000-01-01"
                              : null,
                        granted_by: baseUser.id,
                        granted_at: baseUser.created_at,
                      },
                    ]
                  : [],
            });
          default:
            return Response.json({});
        }
      });
      render(
        <QueryProvider>
          <TenantStoreDetailContainer storeId="store-01" />
          <StoreAccessQueryProbe />
        </QueryProvider>,
      );

      const actions = within(await screen.findByRole("region", { name: "店舗業務" }));
      if (mode === "full") await screen.findByText("アクセス情報を取得済み");
      expect(actions.getByRole("link", { name: "薬歴業務を開く" })).toHaveAttribute(
        "href",
        "/tenant/medication-history?storeId=store-01",
      );
      const link = (name: string) => actions.queryByRole("link", { name })?.getAttribute("href");
      expect(link("店舗管理を開く")).toBe(canManage ? "/tenant/manage/stores/store-01" : undefined);
      await waitFor(() =>
        expect(link("研修・資格実績を開く")).toBe(
          canTrain ? "/tenant/professional-development" : undefined,
        ),
      );
      const settings = (name: string) =>
        actions.queryByRole("button", { name })?.getAttribute("aria-controls");
      expect(settings("店舗の薬歴設定を開く")).toBe(canEdit ? "store-care-settings" : undefined);
      await waitFor(() =>
        expect(settings("薬歴の個人設定を開く")).toBe(
          canEdit ? "personal-care-settings" : undefined,
        ),
      );
      const personalSettings = actions.queryByRole("button", { name: "薬歴の個人設定を開く" });
      if (personalSettings) await userEvent.click(personalSettings);
      const panel = document.querySelector("#personal-care-settings details");
      expect(panel?.hasAttribute("open") ?? false).toBe(canEdit);
    },
  );

  it("TC-14: 法人一般者（閲覧専用）は法人ホームで閲覧専用バッジが表示され業務画面へ切替でき、店舗一般者は管理導線が出ない", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseUser, roles: ["tenant_viewer"] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "corporation_viewer",
          is_corporation_admin: false,
          is_corporation_viewer: true,
          stores: [
            {
              id: "store-1",
              name: "さくら本店",
              business_status: "open",
              closed_store_view_enabled: false,
              access_mode: "read_only",
              is_store_admin: false,
              permissions: [],
            },
          ],
          recommended_route: "/tenant",
          empty_state_kind: "none",
        });
      }
      return Response.json({});
    });

    const viewerRender = render(
      <QueryProvider>
        <TenantHomeContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { name: "法人ホーム" })).toBeVisible();
    expect(screen.getAllByText("法人一般者（閲覧専用）").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("navigation", { name: "パンくずリスト" })).toBeVisible();
    expect(screen.getByRole("link", { name: "業務画面へ切替" })).toHaveAttribute(
      "href",
      "/tenant/stores",
    );
    expect(screen.getByRole("link", { name: "店舗管理を開く" })).toHaveAttribute(
      "href",
      "/tenant/manage/stores",
    );
    viewerRender.unmount();

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(baseUser);
      if (url.endsWith("/api/tenant/stores/store-1")) {
        return Response.json({
          id: "store-1",
          name: "さくら本店",
          business_status: "open",
          closed_store_view_enabled: false,
          access_mode: "full",
          can_edit: false,
          is_corporation_admin: false,
          is_corporation_viewer: false,
          is_store_admin: false,
          permissions: ["medication_history_read"],
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantStoreDetailContainer storeId="store-1" />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { level: 1, name: "さくら本店" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "管理画面へ切替" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /サイドメニュー/ })).not.toBeInTheDocument();
  });

  it("TC-16: 法人一般者は全社ユーザー管理・店舗管理詳細で編集UIが非表示になる", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseUser, roles: ["tenant_viewer"] });
      }
      if (url.endsWith("/api/tenant/access/me")) {
        return Response.json({
          user_id: "user-1",
          staff_id: "staff-1",
          login_id: "viewer",
          family_name: "閲覧",
          given_name: "太郎",
          active: true,
          admin_tier: "corporation_viewer",
          is_corporation_admin: false,
          is_corporation_viewer: true,
          managed_store_ids: [],
          managed_stores: [],
          job_title_id: null,
          job_title_name: null,
          permissions: [],
        });
      }
      if (url.endsWith("/api/tenant/access/accounts")) {
        return Response.json([
          {
            user_id: "user-2",
            staff_id: "staff-2",
            login_id: "staff-002",
            family_name: "山田",
            given_name: "花子",
            active: true,
            admin_tier: "store_user",
            is_corporation_admin: false,
            is_corporation_viewer: false,
            managed_store_ids: [],
            managed_stores: [],
            job_title_id: null,
            job_title_name: "薬剤師",
            permissions: [
              {
                id: "perm-1",
                operation: "medication_history_read",
                target_scope: "store",
                store_id: "store-1",
                store_name: "さくら本店",
                conditions: {},
                valid_from: null,
                valid_to: null,
                granted_by: "user-1",
                granted_at: "2026-12-01T00:00:00Z",
              },
            ],
          },
        ]);
      }
      if (url.endsWith("/api/tenant/stores/store-1")) {
        return Response.json({
          id: "store-1",
          name: "さくら本店",
          business_status: "open",
          closed_store_view_enabled: false,
          access_mode: "read_only",
          can_edit: false,
          is_corporation_admin: false,
          is_corporation_viewer: true,
          is_store_admin: false,
          permissions: [],
        });
      }
      return Response.json({});
    });

    const staffRender = render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    expect(
      await screen.findByText("法人一般者（閲覧専用）はスタッフ・権限の変更を行えません。"),
    ).toBeVisible();
    expect(await screen.findByRole("link", { name: "山田 花子" })).toHaveAttribute(
      "href",
      "/tenant/staff/user-2?from=users",
    );
    expect(screen.queryByRole("button", { name: "スタッフを登録" })).not.toBeInTheDocument();
    staffRender.unmount();

    render(
      <QueryProvider>
        <TenantManageStoreDetailContainer storeId="store-1" />
      </QueryProvider>,
    );

    expect(
      await screen.findByText("法人一般者（閲覧専用）のため、この店舗の設定変更は行えません。"),
    ).toBeVisible();
    await user.click(screen.getByRole("tab", { name: "この店舗のユーザー" }));
    expect(await screen.findByRole("link", { name: "詳細を開く" })).toHaveAttribute(
      "href",
      "/tenant/staff/user-2?from=store&storeId=store-1&storeName=%E3%81%95%E3%81%8F%E3%82%89%E6%9C%AC%E5%BA%97",
    );
  });

  it("TC-16: 店舗管理者は管理対象店舗のみ編集可・管理対象外店舗は閲覧のみと表示される", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(baseUser);
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "store_admin",
          is_corporation_admin: false,
          is_corporation_viewer: false,
          stores: [
            {
              id: "store-1",
              name: "管理対象店",
              pharmacy_name: "さくら薬局 管理対象店",
              business_status: "open",
              closed_store_view_enabled: false,
              access_mode: "full",
              is_store_admin: true,
              permissions: ["store_settings_manage"],
            },
            {
              id: "store-2",
              name: "対象外店",
              business_status: "open",
              closed_store_view_enabled: false,
              access_mode: "full",
              is_store_admin: false,
              permissions: ["medication_history_read"],
            },
          ],
          recommended_route: "/tenant",
          empty_state_kind: "none",
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantManageStoresContainer />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("さくら薬局 管理対象店")).toBeVisible();
      expect(screen.getByText("管理対象（編集可）")).toBeVisible();
      expect(screen.getByText("管理対象外（閲覧のみ）")).toBeVisible();
    });
  });

  it("AC-01-5a / AC-01-5b: 法人一般者は薬歴設定を閲覧専用で確認でき、店舗0件時は業務画面切替リンクが非表示になる", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseUser, roles: ["tenant_viewer"] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "corporation_viewer",
          is_corporation_admin: false,
          is_corporation_viewer: true,
          stores: [],
          recommended_route: "/tenant",
          empty_state_kind: "corporation_admin_empty",
        });
      }
      if (url.endsWith("/api/tenant/stores/store-1")) {
        return Response.json({
          id: "store-1",
          name: "さくら本店",
          business_status: "open",
          closed_store_view_enabled: false,
          access_mode: "read_only",
          can_edit: false,
          is_corporation_admin: false,
          is_corporation_viewer: true,
          is_store_admin: false,
          permissions: [],
        });
      }
      if (url.endsWith("/api/tenant/access/accounts")) {
        return Response.json([]);
      }
      if (url.includes("/api/tenant/medication-history/settings")) {
        return Response.json({
          local: {
            version: "v1",
            checklists: { counseling: ["確認"] },
            nsips_change_policy: "reopen",
          },
          inherited: {
            version: "v1",
            checklists: { counseling: ["確認"] },
            nsips_change_policy: "reopen",
          },
          event_types: [{ id: "counseling", name: "服薬指導", active: true, custom: false }],
        });
      }
      return Response.json({});
    });

    const homeRender = render(
      <QueryProvider>
        <TenantHomeContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { name: "法人ホーム" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "業務画面へ切替" })).not.toBeInTheDocument();
    const corpSummary = screen.getByText("法人の薬歴設定");
    await user.click(corpSummary);
    expect(await screen.findByLabelText("チェック項目")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "薬歴設定を保存" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "追加" })).not.toBeInTheDocument();
    homeRender.unmount();

    render(
      <QueryProvider>
        <TenantManageStoreDetailContainer storeId="store-1" />
      </QueryProvider>,
    );

    expect(
      await screen.findByText("法人一般者（閲覧専用）のため、この店舗の設定変更は行えません。"),
    ).toBeVisible();
    const storeSummary = screen.getByText("店舗の薬歴設定");
    await user.click(storeSummary);
    expect(await screen.findByLabelText("完了後にNSIPSが変更されたとき")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "薬歴設定を保存" })).not.toBeInTheDocument();
  });
});
