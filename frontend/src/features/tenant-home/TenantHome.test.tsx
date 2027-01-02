import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { TenantHomeContainer } from "./TenantHomeContainer";
import { TenantStoreDetailContainer } from "./TenantStoreDetailContainer";
import { TenantStoreListContainer } from "./TenantStoreListContainer";

const replaceMock = vi.fn();
const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: pushMock,
  }),
}));

const tenantUser = {
  id: "user-1",
  email: null,
  login_id: "staff-001",
  display_name: "薬局太郎",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: [],
  status: "active" as const,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

describe("TenantHome / TenantStoreList / TenantStoreDetail", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
    pushMock.mockReset();
  });

  it.each([false, true])("店舗利用者はトップに留まる（複数店舗=%s）", async (multiple) => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantUser);
      if (url.endsWith("/api/tenant/stores")) {
        const store = {
          id: "store-1",
          name: "さくら薬局 鎌倉店",
          business_status: "open",
          closed_store_view_enabled: false,
          access_mode: "full",
          is_store_admin: false,
          permissions: ["medication_history_read"],
        };
        return Response.json({
          admin_tier: "store_user",
          is_corporation_admin: false,
          stores: multiple ? [{ ...store, id: "store-2" }, store] : [store],
          recommended_route: "/tenant/stores/store-1",
          empty_state_kind: "none",
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantHomeContainer />
      </QueryProvider>,
    );

    expect((await screen.findAllByRole("link", { name: "店舗画面を開く" })).length).toBeGreaterThan(
      0,
    );
    expect(replaceMock).not.toHaveBeenCalledWith("/tenant/stores/store-1");
  });

  it("キャッシュされた案内先があってもトップに留まる", async () => {
    const store = {
      id: "store-1",
      name: "さくら薬局 鎌倉店",
      business_status: "open",
      closed_store_view_enabled: false,
      access_mode: "full",
      is_store_admin: false,
      permissions: ["medication_history_read"],
    };
    const cached = {
      admin_tier: "store_user",
      is_corporation_admin: false,
      stores: [store, { ...store, id: "store-2" }],
      recommended_route: "/tenant/stores/store-1",
      empty_state_kind: "none",
    };
    const requestedLanding = vi.fn();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantUser);
      if (url.endsWith("/api/tenant/stores")) requestedLanding();
      return Response.json(cached);
    });

    const view = render(
      <QueryProvider>
        <TenantHomeContainer />
      </QueryProvider>,
    );

    await screen.findAllByRole("link", { name: "店舗画面を開く" });
    view.rerender(<QueryProvider>{null}</QueryProvider>);
    replaceMock.mockClear();
    view.rerender(
      <QueryProvider>
        <TenantHomeContainer />
      </QueryProvider>,
    );

    expect((await screen.findAllByRole("link", { name: "店舗画面を開く" })).length).toBeGreaterThan(
      0,
    );
    expect(replaceMock).not.toHaveBeenCalledWith("/tenant/stores/store-1");
    expect(requestedLanding).toHaveBeenCalledTimes(1);
  });

  it("認可済み店舗詳細を開いたときだけ最終利用店舗を記録する", async () => {
    const savedUrls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantUser);
      if (init?.method === "PUT" && url.endsWith("/last-visit")) {
        savedUrls.push(url);
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/api/tenant/stores/store-1")) {
        return Response.json({
          id: "store-1",
          name: "さくら薬局 鎌倉店",
          business_status: "open",
          closed_store_view_enabled: false,
          access_mode: "full",
          can_edit: true,
          is_corporation_admin: false,
          is_store_admin: false,
          permissions: ["medication_history_read"],
        });
      }
      return Response.json({ detail: "アクセスできません。" }, { status: 403 });
    });

    const view = render(
      <QueryProvider>
        <TenantStoreDetailContainer storeId="store-1" />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { name: "店舗ステータス" })).toBeVisible();
    await waitFor(() => expect(savedUrls).toEqual(["/api/tenant/stores/store-1/last-visit"]));
    view.rerender(
      <QueryProvider>
        <TenantStoreDetailContainer storeId="denied-store" />
      </QueryProvider>,
    );
    await screen.findByRole("region", { name: "アクセス拒否" });
    expect(savedUrls).toEqual(["/api/tenant/stores/store-1/last-visit"]);
  });

  it("利用可能店舗が1件の法人管理者は自動遷移せず法人ホーム（管理メニュー＋店舗一覧）を表示する", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...tenantUser, roles: ["tenant_admin"] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "corporation_admin",
          is_corporation_admin: true,
          stores: [
            {
              id: "store-1",
              name: "さくら薬局 鎌倉店",
              business_status: "open",
              closed_store_view_enabled: false,
              access_mode: "full",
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

    render(
      <QueryProvider>
        <TenantHomeContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { name: "法人ホーム" })).toBeVisible();
    expect(screen.getByRole("link", { name: "スタッフ・権限管理を開く" })).toHaveAttribute(
      "href",
      "/tenant/staff",
    );
    expect(screen.getByText("さくら薬局 鎌倉店")).toBeVisible();
    expect(replaceMock).not.toHaveBeenCalled();
  });

  it("利用可能店舗が0件の一般利用者には案内とログアウト操作を表示し、0件の法人管理者には管理メニュー付き空状態を表示する", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantUser);
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "store_user",
          is_corporation_admin: false,
          stores: [],
          recommended_route: "/tenant",
          empty_state_kind: "store_user_no_stores",
        });
      }
      return Response.json({});
    });

    const first = render(
      <QueryProvider>
        <TenantHomeContainer />
      </QueryProvider>,
    );

    expect(
      await screen.findByText("利用可能な店舗がありません（管理者に権限設定を依頼してください）"),
    ).toBeVisible();
    expect(screen.getAllByRole("button", { name: "ログアウト" }).length).toBeGreaterThanOrEqual(1);
    first.unmount();

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...tenantUser, roles: ["tenant_admin"] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "corporation_admin",
          is_corporation_admin: true,
          stores: [],
          recommended_route: "/tenant",
          empty_state_kind: "corporation_admin_empty",
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantHomeContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("利用可能な店舗はありません。")).toBeVisible();
    expect(screen.getByRole("link", { name: "スタッフ・権限管理を開く" })).toBeVisible();
  });

  it("店舗一覧画面では1件でも自動遷移せず一覧を表示し、店舗詳細で403時は保護データを表示しない", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantUser);
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "store_user",
          is_corporation_admin: false,
          stores: [
            {
              id: "store-1",
              name: "閉店オプション店",
              business_status: "closed",
              closed_store_view_enabled: true,
              access_mode: "read_only",
              is_store_admin: false,
              permissions: ["medication_history_read"],
            },
          ],
          recommended_route: "/tenant/stores/store-1",
          empty_state_kind: "none",
        });
      }
      if (url.endsWith("/api/tenant/stores/denied-store")) {
        return Response.json(
          {
            code: "STORE_ACCESS_DENIED",
            detail: "指定された店舗にアクセスする権限がありません。",
          },
          { status: 403 },
        );
      }
      return Response.json({});
    });

    const listRender = render(
      <QueryProvider>
        <TenantStoreListContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("閉店オプション店")).toBeVisible();
    expect(screen.getByText("閲覧専用")).toBeVisible();
    expect(screen.getByRole("link", { name: "店舗画面を開く" })).toHaveAttribute(
      "href",
      "/tenant/stores/store-1",
    );
    expect(
      within(screen.getByRole("region", { name: "よく使う機能" })).queryByRole("link", {
        name: "薬歴業務",
      }),
    ).toBeNull();
    expect(replaceMock).not.toHaveBeenCalled();
    listRender.unmount();

    render(
      <QueryProvider>
        <TenantStoreDetailContainer storeId="denied-store" />
      </QueryProvider>,
    );

    expect(await screen.findByText("指定された店舗にアクセスする権限がありません。")).toBeVisible();
    expect(screen.getByRole("link", { name: "店舗一覧へ戻る" })).toHaveAttribute(
      "href",
      "/tenant/stores",
    );
  });

  it("ログアウト実行時は /login?next=... への未認証リダイレクトを発火せず /login へ遷移する", async () => {
    const user = userEvent.setup();
    let loggedOut = false;
    let postLogoutAuthCalls = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/auth/logout") && method === "POST") {
        loggedOut = true;
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/api/auth/refresh") && method === "POST") {
        return Response.json({ detail: "Unauthorized" }, { status: 401 });
      }
      if (url.endsWith("/api/auth/me")) {
        if (loggedOut) {
          postLogoutAuthCalls += 1;
          return Response.json({ detail: "Unauthorized" }, { status: 401 });
        }
        return Response.json({ ...tenantUser, roles: ["tenant_admin"] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "corporation_admin",
          is_corporation_admin: true,
          stores: [],
          recommended_route: "/tenant",
          empty_state_kind: "corporation_admin_empty",
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantHomeContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { name: "法人ホーム" })).toBeVisible();
    await user.click(
      within(screen.getByRole("region", { name: "よく使う機能" })).getByRole("button", {
        name: "ログアウト",
      }),
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login");
      expect(postLogoutAuthCalls).toBeGreaterThanOrEqual(1);
    });
    expect(replaceMock).not.toHaveBeenCalledWith("/login?next=%2Ftenant");
  });

  it("店舗へのアクセスが再取得で拒否されたら設定フォームを閉じる", async () => {
    const user = userEvent.setup();
    let denied: boolean = false;
    const deniedDetail = "この店舗にアクセスする権限がありません。";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantUser);
      if (url.endsWith("/api/tenant/stores/store-1")) {
        return denied
          ? Response.json({ code: "STORE_ACCESS_DENIED", detail: deniedDetail }, { status: 403 })
          : Response.json({
              id: "store-1",
              name: "さくら薬局",
              business_status: "open",
              closed_store_view_enabled: false,
              access_mode: "full",
              can_edit: true,
              is_corporation_admin: false,
              is_store_admin: true,
              permissions: ["store_settings_manage"],
            });
      }
      return Response.json({
        local: {
          version: null,
          checklists: { prescription: ["店舗の確認事項"] },
          nsips_change_policy: null,
        },
        inherited: null,
        event_types: [{ id: "prescription", name: "処方箋受付", custom: false, active: true }],
      });
    });

    render(
      <QueryProvider>
        <TenantStoreDetailContainer storeId="store-1" />
      </QueryProvider>,
    );

    await user.click(await screen.findByText("店舗の薬歴設定"));
    expect(await screen.findByRole("textbox", { name: "チェック項目" })).toBeVisible();

    denied = true;
    fireEvent(window, new Event("visibilitychange"));

    expect(await screen.findByText(deniedDetail)).toBeVisible();
    expect(screen.queryByText("店舗の薬歴設定")).toBeNull();
    expect(screen.queryByRole("textbox", { name: "チェック項目" })).toBeNull();
  });
});
