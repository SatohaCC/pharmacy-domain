import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ComponentProps, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AUTH_LAST_REFRESH_KEY } from "@/features/auth/api";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { fetchTenantCorporation } from "./api";
import { TenantConsoleShell } from "./TenantConsoleShell";
import { TenantHomeContainer } from "./TenantHomeContainer";
import { TenantManagementShell } from "./TenantManagementShell";
import { TenantManageStoresContainer } from "./TenantManageStoresContainer";
import { TenantRouteFrame } from "./TenantRouteFrame";
import { TenantStoreCards } from "./TenantStoreCards";
import { TenantWorkShell } from "./TenantWorkShell";
import { resolveTenantActiveSection, resolveTenantShellMode } from "./tenantNav";

let headerBadgeRenderCount = 0;

// 本物の TenantConsoleHeader をそのまま描画し、非 memo の Badge 描画回数からヘッダー再レンダリングを直接検知する。
vi.mock("@/shared/ui/badge/Badge", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/ui/badge/Badge")>();
  const ActualBadge = actual.Badge;
  return {
    ...actual,
    Badge: function Badge(props: ComponentProps<typeof ActualBadge>) {
      if (
        typeof props.children === "string" &&
        (props.children.startsWith("ログイン店舗:") || props.children === "店舗未選択")
      ) {
        headerBadgeRenderCount += 1;
      }
      return <ActualBadge {...props} />;
    },
  };
});

const replaceMock = vi.fn();
const routerMock = {
  replace: replaceMock,
  push: vi.fn(),
};
let currentPathname = "/tenant";

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
  usePathname: () => currentPathname,
}));

const baseTenantUser = {
  id: "tenant-user-1",
  email: null,
  login_id: "corp-admin-01",
  display_name: "法人 太郎",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: ["tenant_admin" as const],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

const baseStaffAccess = {
  user_id: baseTenantUser.id,
  staff_id: "staff-1",
  login_id: baseTenantUser.login_id,
  family_name: "法人",
  given_name: "太郎",
  active: true,
  admin_tier: "corporation_admin",
  is_corporation_admin: true,
  managed_store_ids: [],
  managed_stores: [],
  job_title_id: null,
  job_title_name: null,
  permissions: [],
};

const baseStore = {
  id: "store-1",
  name: "さくら本店",
  business_status: "open" as const,
  closed_store_view_enabled: false,
  access_mode: "full" as const,
  is_store_admin: false,
  permissions: ["medication_history_read" as const],
};

function makeLanding(
  adminTier: "corporation_admin" | "corporation_viewer" | "store_admin" | "store_user",
  stores = [baseStore],
) {
  return {
    admin_tier: adminTier,
    is_corporation_admin: adminTier === "corporation_admin",
    is_corporation_viewer: adminTier === "corporation_viewer",
    stores,
    recommended_route:
      adminTier === "corporation_admin" || adminTier === "corporation_viewer" || stores.length !== 1
        ? "/tenant"
        : `/tenant/stores/${stores[0]?.id}`,
    empty_state_kind: "none" as const,
  };
}

function InteractiveTenantChild({
  label,
  mode = "management",
}: {
  label: string;
  mode?: "management" | "work";
}) {
  const [text, setText] = useState("");
  if (mode === "work") {
    return (
      <TenantWorkShell title={label} isLoggingOut={false} onLogout={vi.fn()}>
        <label>
          作業メモ
          <input value={text} onChange={(event) => setText(event.target.value)} />
        </label>
      </TenantWorkShell>
    );
  }
  return (
    <TenantManagementShell
      title={label}
      user={baseTenantUser}
      adminTier="corporation_admin"
      activeSection="home"
      breadcrumbs={[{ label }]}
      isLoggingOut={false}
      onLogout={vi.fn()}
    >
      <label>
        作業メモ
        <input value={text} onChange={(event) => setText(event.target.value)} />
      </label>
    </TenantManagementShell>
  );
}

function ProtectedChildSpy({ onMount }: { onMount: () => void }) {
  const auth = useScopeAuthGuard("tenant");
  if (auth.ready) {
    onMount();
  }
  return <div data-testid="protected-child">保護された業務データ</div>;
}

function LogoutControlChild() {
  const tenantConsole = useTenantConsoleContext();
  if (!tenantConsole) return null;
  return (
    <div>
      {tenantConsole.logoutErrorMessage && (
        <div role="alert">
          {tenantConsole.logoutErrorMessage}
          <button type="button" onClick={tenantConsole.onDismissLogoutError}>
            ログアウトエラーを閉じる
          </button>
        </div>
      )}
      <button type="button" disabled={tenantConsole.isLoggingOut} onClick={tenantConsole.onLogout}>
        {tenantConsole.isLoggingOut ? "ログアウト中…" : "ログアウト"}
      </button>
    </div>
  );
}

function ExpiryTriggerChild() {
  const auth = useScopeAuthGuard("tenant");
  if (!auth.ready) return <div>待機中</div>;
  return (
    <div>
      <span data-testid="corp-secret">法人情報本体</span>
      <button
        type="button"
        onClick={() => {
          void fetchTenantCorporation().catch(() => {});
        }}
      >
        法人情報取得
      </button>
    </div>
  );
}

function ConcurrentApiChild() {
  const [done, setDone] = useState(false);
  return (
    <div>
      <button
        type="button"
        onClick={() => {
          void fetchTenantCorporation()
            .catch(() => {})
            .finally(() => setDone(true));
        }}
      >
        並行API呼び出し
      </button>
      {done ? <span>並行API完了</span> : null}
    </div>
  );
}

describe("TenantConsoleShell", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    globalThis.localStorage.removeItem(AUTH_LAST_REFRESH_KEY);
    replaceMock.mockReset();
    currentPathname = "/tenant";
    headerBadgeRenderCount = 0;
  });

  it("AC-01/AC-03/AC-05: 共通ヘッダーは4項目だけを表示し、リンクが使え、遷移と子画面操作では再描画されない", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(baseTenantUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin"));
      }
      return Response.json({});
    });

    const view = render(
      <QueryProvider>
        <TenantConsoleShell>
          <InteractiveTenantChild label="法人ホーム" />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    const header = await screen.findByRole("banner");
    expect(within(header).getByRole("link", { name: "トップページ" })).toHaveAttribute(
      "href",
      "/tenant",
    );
    expect(within(header).queryByRole("link", { name: "患者一覧" })).toBeNull();
    expect(within(header).getByText("法人 太郎")).toBeVisible();
    expect(within(header).getByText("店舗未選択")).toBeVisible();
    expect(within(header).getAllByRole("link")).toHaveLength(1);
    expect(within(header).queryByRole("button", { name: "ログアウト" })).toBeNull();
    expect(document.querySelectorAll("header")).toHaveLength(1);
    expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
    expect(headerBadgeRenderCount).toBe(1);

    const nav = screen.getByRole("navigation", { name: "法人・店舗管理メニュー" });
    const links = within(nav).getAllByRole("link");
    expect(links).toHaveLength(14);
    expect(within(nav).getByRole("link", { name: "管理ホーム" })).toHaveAttribute(
      "aria-current",
      "page",
    );

    // 子画面のフォーム入力ではヘッダーは再レンダリングされない。
    await user.type(screen.getByLabelText("作業メモ"), "テスト入力");
    expect(headerBadgeRenderCount).toBe(1);

    // 孤立 8 画面を含む管理ルートへ遷移してもヘッダーは再レンダリングされない。
    for (const [nextPath, nextTitle, activeLinkName] of [
      ["/tenant/facility-standards", "施設基準管理", "施設基準"],
      ["/tenant/periodic-reports", "定期行政報告管理", "定期報告"],
      ["/tenant/pharmacist-notices", "薬剤師異動届出追跡", "薬剤師異動届"],
      ["/tenant/pharmacy-recognitions", "薬局認定登録", "薬局認定"],
      ["/tenant/public-program-designations", "公費負担医療などの指定登録", "公費指定"],
      ["/tenant/group-assessments", "同一グループ判定", "同一グループ判定"],
      ["/tenant/data-successions", "データ承継", "データ承継"],
      ["/tenant/retention-exports", "法定保存データ出力", "法定保存出力"],
      ["/tenant/corporation/terminal-certificates", "端末証明書管理", "端末証明書管理"],
      ["/tenant/corporation", "自法人情報・法人間関係", "自法人情報"],
      ["/tenant/staff", "スタッフ・権限管理", "全社ユーザー管理"],
      ["/tenant/manage/stores", "店舗管理", "店舗管理"],
      ["/tenant/audit", "監査・不審アクセス", "監査・不審アクセス"],
    ] as const) {
      currentPathname = nextPath;
      view.rerender(
        <QueryProvider>
          <TenantConsoleShell>
            <InteractiveTenantChild label={nextTitle} />
          </TenantConsoleShell>
        </QueryProvider>,
      );

      expect(screen.getByRole("heading", { level: 1, name: nextTitle })).toBeVisible();
      const updatedNav = screen.getByRole("navigation", { name: "法人・店舗管理メニュー" });
      const activeLinks = updatedNav.querySelectorAll('a[aria-current="page"]');
      expect(activeLinks).toHaveLength(1);
      expect(activeLinks[0]).toHaveTextContent(activeLinkName);
      expect(document.querySelectorAll("header")).toHaveLength(1);
      expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
      expect(headerBadgeRenderCount).toBe(1);
    }
  });

  it("AC-04: ホームで選んだアクセス可能店舗を保持し、ヘッダー表示と業務対象を更新する", async () => {
    currentPathname = "/tenant/stores/store-1";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(baseTenantUser);
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(
          makeLanding("corporation_admin", [
            baseStore,
            { ...baseStore, id: "store-2", name: "さくら支店" },
          ]),
        );
      }
      if (url.endsWith("/api/tenant/access/me")) {
        return Response.json(baseStaffAccess);
      }
      return Response.json({});
    });

    const view = render(
      <QueryProvider>
        <TenantConsoleShell>
          <InteractiveTenantChild label="店舗" />
          <TenantStoreCards
            stores={[baseStore, { ...baseStore, id: "store-2", name: "さくら支店" }]}
          />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    const header = await screen.findByRole("banner");
    expect(within(header).getByText("ログイン店舗: さくら本店")).toBeVisible();
    expect(within(header).getByRole("link", { name: "患者一覧" })).toHaveAttribute(
      "href",
      "/tenant/patients?storeId=store-1",
    );
    const initialHeaderBadgeRenderCount = headerBadgeRenderCount;
    expect(initialHeaderBadgeRenderCount).toBeGreaterThan(0);

    const secondStoreCard = screen.getByText("さくら支店").closest("li");
    expect(secondStoreCard).not.toBeNull();
    expect(
      within(secondStoreCard as HTMLElement).getByRole("link", { name: "店舗画面を開く" }),
    ).toHaveAttribute("href", "/tenant/stores/store-2");
    await userEvent
      .setup()
      .click(within(secondStoreCard as HTMLElement).getByRole("link", { name: "店舗画面を開く" }));
    expect(within(screen.getByRole("banner")).getByText("ログイン店舗: さくら支店")).toBeVisible();
    currentPathname = "/tenant/stores/store-2";
    view.rerender(
      <QueryProvider>
        <TenantConsoleShell>
          <InteractiveTenantChild label="別店舗" />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    expect(within(screen.getByRole("banner")).getByText("ログイン店舗: さくら支店")).toBeVisible();
    expect(
      within(screen.getByRole("banner")).getByRole("link", { name: "患者一覧" }),
    ).toHaveAttribute("href", "/tenant/patients?storeId=store-2");
    expect(headerBadgeRenderCount).toBe(initialHeaderBadgeRenderCount + 1);

    currentPathname = "/tenant/stores/store-1";
    view.rerender(
      <QueryProvider>
        <TenantConsoleShell>
          <InteractiveTenantChild label="ブラウザー履歴で店舗1へ" />
        </TenantConsoleShell>
      </QueryProvider>,
    );
    expect(within(screen.getByRole("banner")).getByText("ログイン店舗: さくら本店")).toBeVisible();
  });

  it("AC-02/AC-06: 固定情報は画面遷移・ホーム再訪・フォーカス復帰で再取得されない", async () => {
    let userRequests = 0;
    let landingRequests = 0;
    let accessRequests = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        userRequests += 1;
        return Response.json(baseTenantUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        landingRequests += 1;
        return Response.json(makeLanding("corporation_admin"));
      }
      if (url.endsWith("/api/tenant/access/me")) {
        accessRequests += 1;
        return Response.json(baseStaffAccess);
      }
      return Response.json({});
    });

    const view = render(
      <QueryProvider>
        <TenantConsoleShell>
          <InteractiveTenantChild label="店舗管理" />
        </TenantConsoleShell>
      </QueryProvider>,
    );
    expect(await screen.findByRole("heading", { name: "店舗管理" })).toBeVisible();
    expect(userRequests).toBe(1);
    expect(landingRequests).toBe(1);
    expect(accessRequests).toBe(1);

    currentPathname = "/tenant/manage/stores";
    view.rerender(
      <QueryProvider>
        <TenantConsoleShell>
          <TenantManageStoresContainer />
        </TenantConsoleShell>
      </QueryProvider>,
    );
    expect(await screen.findByRole("heading", { name: "店舗管理" })).toBeVisible();
    expect(landingRequests).toBe(1);

    currentPathname = "/tenant/facility-standards";
    view.rerender(
      <QueryProvider>
        <TenantConsoleShell>
          <InteractiveTenantChild label="施設基準" />
        </TenantConsoleShell>
      </QueryProvider>,
    );
    expect(screen.getByRole("heading", { name: "施設基準" })).toBeVisible();

    fireEvent.blur(window);
    fireEvent.focus(window);
    await waitFor(() => {
      expect(userRequests).toBe(1);
      expect(landingRequests).toBe(1);
      expect(accessRequests).toBe(1);
    });

    currentPathname = "/tenant";
    view.rerender(
      <QueryProvider>
        <TenantConsoleShell>
          <TenantHomeContainer />
        </TenantConsoleShell>
      </QueryProvider>,
    );
    expect(await screen.findByRole("heading", { name: "法人ホーム" })).toBeVisible();
    expect(userRequests).toBe(1);
    expect(landingRequests).toBe(1);
    expect(accessRequests).toBe(1);
  });

  it("ホーム導線: ヘッダーから外した業務・研修・管理・ログアウト導線はホームで使える", async () => {
    currentPathname = "/tenant";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(baseTenantUser);
      if (url.endsWith("/api/tenant/stores"))
        return Response.json(makeLanding("corporation_admin"));
      if (url.endsWith("/api/tenant/access/me")) {
        return Response.json(baseStaffAccess);
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantConsoleShell>
          <TenantHomeContainer />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    const header = await screen.findByRole("banner");
    expect(within(header).getAllByRole("link")).toHaveLength(1);
    const actions = await screen.findByRole("region", { name: "よく使う機能" });
    expect(within(actions).queryByRole("link", { name: "薬歴業務" })).toBeNull();
    await userEvent.setup().click(within(header).getByRole("button", { name: "法人 太郎" }));
    expect(within(header).getByRole("button", { name: "ログアウト" })).toBeVisible();
    for (const name of ["研修・資格実績", "薬局認定", "管理画面"]) {
      expect(within(actions).getByRole("link", { name })).toBeVisible();
    }
  });

  it("ホーム導線: staff_id がない場合は研修・資格実績を表示しない", async () => {
    currentPathname = "/tenant";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(baseTenantUser);
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin"));
      }
      if (url.endsWith("/api/tenant/access/me")) {
        return Response.json({ ...baseStaffAccess, staff_id: null });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantConsoleShell>
          <TenantHomeContainer />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    const actions = await screen.findByRole("region", { name: "よく使う機能" });
    expect(within(actions).queryByRole("link", { name: "研修・資格実績" })).toBeNull();
  });

  it("AC-01: 業務ルート間遷移ではサイドバーなし・単一ランドマークが維持される", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(baseTenantUser);
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin"));
      }
      return Response.json({});
    });

    currentPathname = "/tenant/stores";
    const view = render(
      <QueryProvider>
        <TenantConsoleShell>
          <InteractiveTenantChild label="店舗一覧" mode="work" />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    const header = await screen.findByRole("banner");
    expect(within(header).getAllByRole("link")).toHaveLength(1);
    expect(within(header).queryByRole("link", { name: "薬歴業務" })).toBeNull();
    for (const [nextPath, label] of [
      ["/tenant/stores/store-1", "さくら本店"],
      ["/tenant/medication-history", "薬歴業務"],
      ["/tenant/professional-development", "資格更新・研修・地域活動実績"],
    ] as const) {
      currentPathname = nextPath;
      view.rerender(
        <QueryProvider>
          <TenantConsoleShell>
            <InteractiveTenantChild label={label} mode="work" />
          </TenantConsoleShell>
        </QueryProvider>,
      );
      expect(screen.queryByRole("navigation", { name: "法人・店舗管理メニュー" })).toBeNull();
      expect(document.querySelectorAll("header")).toHaveLength(1);
      expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
    }
  });

  it("権限境界: 法人一般者は10項目のみ表示し、tenant_admin専用ルートでは子画面と保護APIを抑止して権限不足アラートを表示する", async () => {
    const childMountSpy = vi.fn();
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, roles: ["tenant_viewer"] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_viewer"));
      }
      return Response.json({});
    });

    currentPathname = "/tenant/group-assessments";
    render(
      <QueryProvider>
        <TenantConsoleShell>
          <TenantRouteFrame
            title="同一グループ判定"
            breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "同一グループ判定" }]}
            allowedTiers={["corporation_admin"]}
            deniedMessage="同一グループ判定は法人管理者のみ利用できます。"
          >
            <ProtectedChildSpy onMount={childMountSpy} />
          </TenantRouteFrame>
        </TenantConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "同一グループ判定は法人管理者のみ利用できます。",
    );
    expect(childMountSpy).not.toHaveBeenCalled();
    expect(screen.queryByTestId("protected-child")).toBeNull();

    const nav = screen.getByRole("navigation", { name: "法人・店舗管理メニュー" });
    expect(within(nav).getAllByRole("link")).toHaveLength(10);
    for (const hiddenLabel of [
      "端末証明書管理",
      "同一グループ判定",
      "データ承継",
      "法定保存出力",
    ]) {
      expect(within(nav).queryByRole("link", { name: hiddenLabel })).toBeNull();
    }
    expect(
      fetchSpy.mock.calls.some(([input]) => String(input).includes("/group-assessments")),
    ).toBe(false);
  });

  it("ロール別シェル: 店舗管理者は管理画面で7項目のみ・/tenantでは業務シェル、店舗一般者は常に業務シェルで薬歴業務導線を持つ", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, roles: [] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("store_admin"));
      }
      return Response.json({});
    });

    currentPathname = "/tenant/manage/stores";
    const storeAdminView = render(
      <QueryProvider>
        <TenantConsoleShell>
          <div>店舗管理本文</div>
        </TenantConsoleShell>
      </QueryProvider>,
    );
    const nav = await screen.findByRole("navigation", { name: "法人・店舗管理メニュー" });
    expect(within(nav).getAllByRole("link")).toHaveLength(7);
    for (const label of [
      "店舗管理",
      "全社ユーザー管理",
      "施設基準",
      "定期報告",
      "薬剤師異動届",
      "薬局認定",
      "公費指定",
    ]) {
      expect(within(nav).getByRole("link", { name: label })).toBeVisible();
    }
    for (const hiddenLabel of [
      "端末証明書管理",
      "同一グループ判定",
      "データ承継",
      "法定保存出力",
    ]) {
      expect(within(nav).queryByRole("link", { name: hiddenLabel })).toBeNull();
    }

    currentPathname = "/tenant";
    storeAdminView.rerender(
      <QueryProvider>
        <TenantConsoleShell>
          <div>店舗選択本文</div>
        </TenantConsoleShell>
      </QueryProvider>,
    );
    expect(screen.queryByRole("navigation", { name: "法人・店舗管理メニュー" })).toBeNull();
    expect(within(screen.getByRole("banner")).getAllByRole("link")).toHaveLength(1);
    storeAdminView.unmount();

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, roles: [] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("store_user"));
      }
      return Response.json({});
    });

    currentPathname = "/tenant/facility-standards";
    render(
      <QueryProvider>
        <TenantConsoleShell>
          <div>業務画面本文</div>
        </TenantConsoleShell>
      </QueryProvider>,
    );
    expect(within(await screen.findByRole("banner")).getAllByRole("link")).toHaveLength(1);
    expect(screen.queryByRole("navigation", { name: "法人・店舗管理メニュー" })).toBeNull();
    expect(screen.queryByRole("link", { name: "管理画面へ切替" })).toBeNull();
  });

  it("AC-01: 利用可能店舗0件でも共通ヘッダーは4項目で表示される", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(baseTenantUser);
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin", []));
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantConsoleShell>
          <div>空店舗ホーム</div>
        </TenantConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByText("空店舗ホーム")).toBeVisible();
    const header = await screen.findByRole("banner");
    expect(within(header).getAllByRole("link")).toHaveLength(1);
    expect(within(header).getByText("店舗未選択")).toBeVisible();
  });

  it("認証制御: 未認証・別スコープ・PW強制変更を適切にリダイレクトし、保護画面を開示しない", async () => {
    // 1. 401（リフレッシュも 401）
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me") || url.endsWith("/api/auth/refresh")) {
        return new Response(JSON.stringify({ detail: "unauthorized" }), { status: 401 });
      }
      return Response.json({});
    });

    currentPathname = "/tenant/facility-standards";
    const unauthView = render(
      <QueryProvider>
        <TenantConsoleShell>
          <div data-testid="secret">秘密</div>
        </TenantConsoleShell>
      </QueryProvider>,
    );
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith(expect.stringMatching(/^\/login\?next=/));
    });
    expect(screen.queryByTestId("secret")).toBeNull();
    unauthView.unmount();

    // 2. vendor スコープ
    replaceMock.mockReset();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({
          ...baseTenantUser,
          affiliation_type: "vendor",
          tenant_id: null,
          roles: ["vendor_admin"],
        });
      }
      return Response.json({});
    });
    const wrongScopeView = render(
      <QueryProvider>
        <TenantConsoleShell>
          <div data-testid="secret">秘密</div>
        </TenantConsoleShell>
      </QueryProvider>,
    );
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith(expect.stringMatching(/^\/login\?next=/));
    });
    expect(screen.queryByTestId("secret")).toBeNull();
    wrongScopeView.unmount();

    // 3. パスワード強制変更
    replaceMock.mockReset();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, must_change_password: true });
      }
      return Response.json({});
    });
    render(
      <QueryProvider>
        <TenantConsoleShell>
          <div data-testid="secret">秘密</div>
        </TenantConsoleShell>
      </QueryProvider>,
    );
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith(expect.stringMatching(/^\/change-password\?next=/));
    });
    expect(screen.queryByTestId("secret")).toBeNull();
  });

  it("認証制御: 500エラー時は誤リダイレクトせず再試行UIを表示して復帰でき、ログアウト失敗時も回復できる", async () => {
    const user = userEvent.setup();
    let meAttempts = 0;
    let logoutAttempts = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        meAttempts += 1;
        if (meAttempts === 1) {
          return new Response(JSON.stringify({ detail: "server error" }), { status: 500 });
        }
        return Response.json(baseTenantUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin"));
      }
      if (url.endsWith("/api/auth/logout")) {
        logoutAttempts += 1;
        if (logoutAttempts === 1) {
          return new Response(JSON.stringify({ detail: "logout failed" }), { status: 500 });
        }
        return new Response(null, { status: 204 });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantConsoleShell>
          <LogoutControlChild />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByRole("button", { name: "再試行" })).toBeVisible();
    expect(replaceMock).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "再試行" }));
    expect(await screen.findByRole("button", { name: "ログアウト" })).toBeVisible();

    await user.click(screen.getByRole("button", { name: "ログアウト" }));
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(screen.getByRole("button", { name: "ログアウト" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "ログアウトエラーを閉じる" }));
    expect(screen.queryByRole("alert")).toBeNull();

    await user.click(screen.getByRole("button", { name: "ログアウト" }));
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
  });

  it("認証制御: 子APIのリフレッシュ後401確定時は保護画面を非開示にして /login?next=... へ1回だけ遷移する", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(baseTenantUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin"));
      }
      if (url.endsWith("/api/tenant/corporation") || url.endsWith("/api/auth/refresh")) {
        return new Response(JSON.stringify({ detail: "unauthorized" }), { status: 401 });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantConsoleShell>
          <ExpiryTriggerChild />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByTestId("corp-secret")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "法人情報取得" }));

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledTimes(1);
      expect(replaceMock).toHaveBeenCalledWith("/login?next=%2Ftenant");
    });
    expect(screen.queryByTestId("corp-secret")).toBeNull();
  });

  it("認証制御: ログアウト実行中に子APIの401が返っても /login?next=... へ競合リダイレクトせず /login へ遷移し、二重クリックでも重複送信されない", async () => {
    const user = userEvent.setup();
    let resolveLogout!: (response: Response) => void;
    const logoutPromise = new Promise<Response>((resolve) => {
      resolveLogout = resolve;
    });
    let resolveRefresh401!: () => void;
    const refresh401Promise = new Promise<void>((resolve) => {
      resolveRefresh401 = resolve;
    });
    let logoutCallCount = 0;
    let refreshCallCount = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(baseTenantUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin"));
      }
      if (url.endsWith("/api/auth/logout")) {
        logoutCallCount += 1;
        return logoutPromise;
      }
      if (url.endsWith("/api/auth/refresh")) {
        refreshCallCount += 1;
        const response = new Response(JSON.stringify({ detail: "unauthorized" }), { status: 401 });
        // 401 応答が呼び出し元へ返却・処理された直後に完了通知する。
        queueMicrotask(() => resolveRefresh401());
        return response;
      }
      if (url.endsWith("/api/tenant/corporation")) {
        return new Response(JSON.stringify({ detail: "unauthorized" }), { status: 401 });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantConsoleShell>
          <div>
            <LogoutControlChild />
            <ConcurrentApiChild />
          </div>
        </TenantConsoleShell>
      </QueryProvider>,
    );

    const logoutButton = await screen.findByRole("button", { name: "ログアウト" });
    await user.click(logoutButton);
    await user.click(logoutButton);
    expect(logoutCallCount).toBe(1);

    await user.click(screen.getByRole("button", { name: "並行API呼び出し" }));
    await refresh401Promise;
    expect(await screen.findByText("並行API完了")).toBeVisible();
    expect(refreshCallCount).toBe(1);
    expect(replaceMock).not.toHaveBeenCalled();

    resolveLogout(new Response(null, { status: 204 }));
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledTimes(1);
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
  });

  it("認証制御: 店舗0件のヘッダーのログアウト操作もログアウト中に無効化され重複送信しない", async () => {
    const user = userEvent.setup();
    let resolveLogout!: (response: Response) => void;
    const logoutPromise = new Promise<Response>((resolve) => {
      resolveLogout = resolve;
    });
    let logoutCallCount = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, roles: [] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("store_user", []));
      }
      if (url.endsWith("/api/auth/logout")) {
        logoutCallCount += 1;
        return logoutPromise;
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantConsoleShell>
          <TenantHomeContainer />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    const header = await screen.findByRole("banner");
    await user.click(within(header).getByRole("button", { expanded: false }));
    const logoutButton = await screen.findByRole("button", { name: "ログアウト" });
    await user.click(logoutButton);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "ログアウト中…" })).toBeDisabled();
    });
    expect(logoutCallCount).toBe(1);

    resolveLogout(new Response(null, { status: 204 }));
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledTimes(1);
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
  });

  it("TenantRouteFrame は TenantConsoleShell 外で allowedTiers 指定時に fail-closed で拒否し子をマウントしない", () => {
    const childMountSpy = vi.fn();
    render(
      <QueryProvider>
        <TenantRouteFrame
          title="施設基準管理"
          allowedTiers={["corporation_admin"]}
          deniedMessage="権限がありません。"
        >
          <ProtectedChildSpy onMount={childMountSpy} />
        </TenantRouteFrame>
      </QueryProvider>,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("権限がありません。");
    expect(childMountSpy).not.toHaveBeenCalled();
    expect(screen.queryByTestId("protected-child")).toBeNull();
  });

  it("tenantNav のセクション・モード判定で prefix 衝突を回避する", () => {
    expect(resolveTenantActiveSection("/tenant/corporation/terminal-certificates")).toBe(
      "terminal-certificates",
    );
    expect(resolveTenantActiveSection("/tenant/corporation")).toBe("corporation");
    expect(resolveTenantActiveSection("/tenant/manage/stores/store-1")).toBe("stores");
    expect(resolveTenantActiveSection("/tenant/staff/user-1")).toBe("staff");
    expect(resolveTenantShellMode("/tenant", "store_admin")).toBe("work");
    expect(resolveTenantShellMode("/tenant/manage/stores", "store_admin")).toBe("management");
    expect(resolveTenantShellMode("/tenant/manage/stores", "store_user")).toBe("work");
    expect(resolveTenantShellMode("/tenant/medication-history", "corporation_admin")).toBe("work");
  });
});
