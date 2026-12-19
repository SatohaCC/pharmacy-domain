import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ComponentProps, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useRedirectOnSessionExpiry } from "@/features/stores/useStoreSession";
import { ApiError } from "@/shared/lib/api/apiClient";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { AUTH_LAST_REFRESH_KEY, fetchVendorUsers } from "./api";
import { useDisableVendorUser, useVendorUsers } from "./useAuth";
import { useScopeAuthGuard } from "./useScopeAuthGuard";
import { VendorConsoleShell } from "./VendorConsoleShell";
import { resolveVendorActiveSection } from "./VendorConsoleSidebar";
import { VendorManagementShell } from "./VendorManagementShell";

let headerBadgeRenderCount = 0;

// 本物の VendorConsoleHeader をそのまま描画し、非 memo の Badge 描画回数からヘッダー再レンダリングを直接検知する。
vi.mock("@/shared/ui/badge/Badge", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/ui/badge/Badge")>();
  const ActualBadge = actual.Badge;
  return {
    ...actual,
    Badge: function Badge(props: ComponentProps<typeof ActualBadge>) {
      headerBadgeRenderCount += 1;
      return <ActualBadge {...props} />;
    },
  };
});

const replaceMock = vi.fn();
const routerMock = {
  replace: replaceMock,
  push: vi.fn(),
};
let currentPathname = "/vendor/corporations";

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
  usePathname: () => currentPathname,
}));

const vendorAdminUser = {
  id: "vendor-1",
  email: "admin@vendor.example.com",
  login_id: null,
  display_name: "初期管理者",
  affiliation_type: "vendor" as const,
  tenant_id: null,
  roles: ["vendor_admin" as const],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

function InteractiveVendorChild({ label }: { label: string }) {
  const [text, setText] = useState("");
  return (
    <VendorManagementShell
      title={label}
      breadcrumbs={[{ label }]}
      currentUser={vendorAdminUser}
      isLoggingOut={false}
      onLogout={vi.fn()}
    >
      <label>
        作業メモ
        <input value={text} onChange={(event) => setText(event.target.value)} />
      </label>
    </VendorManagementShell>
  );
}

function GuardedChildWithQuery() {
  const auth = useScopeAuthGuard("vendor");
  const usersQuery = useVendorUsers(auth.ready);
  const disableMutation = useDisableVendorUser();
  const [directApiState, setDirectApiState] = useState("未実行");
  const [manualAuthError, setManualAuthError] = useState<unknown>(null);

  useRedirectOnSessionExpiry(manualAuthError);

  if (!auth.ready) {
    return <div>子ガード待機中…</div>;
  }

  return (
    <div>
      <div>保護された子画面: {usersQuery.data ? `${usersQuery.data.total}件` : "読込中"}</div>
      <div>直接API状態: {directApiState}</div>
      <button type="button" onClick={() => usersQuery.refetch()}>
        子リソース再取得
      </button>
      <button
        type="button"
        onClick={() => {
          void fetchVendorUsers().catch(() => {
            setDirectApiState("失敗");
          });
        }}
      >
        直接API操作
      </button>
      <button
        type="button"
        onClick={() => {
          disableMutation.mutate("vendor-2");
        }}
      >
        ミューテーション操作
      </button>
      <button
        type="button"
        onClick={() => {
          setManualAuthError(new ApiError("HTTP 401", { status: 401, code: "HTTP_ERROR" }));
        }}
      >
        店舗セッション401発火
      </button>
    </div>
  );
}

describe("VendorConsoleShell", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    globalThis.localStorage.removeItem(AUTH_LAST_REFRESH_KEY);
    replaceMock.mockReset();
    currentPathname = "/vendor/corporations";
    headerBadgeRenderCount = 0;
  });

  it("画面遷移・子画面操作を行ってもヘッダーが再レンダリングされず、サイドバー状態と単一ランドマークが維持される", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(vendorAdminUser);
      }
      return Response.json({});
    });

    const view = render(
      <QueryProvider>
        <VendorConsoleShell>
          <InteractiveVendorChild label="法人管理" />
        </VendorConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByText("ベンダー管理")).toBeVisible();
    expect(screen.getByRole("link", { name: "システムベンダーコンソール" })).toHaveAttribute(
      "href",
      "/vendor/corporations",
    );
    expect(screen.getByText("管理者")).toBeVisible();
    expect(screen.getByText("ログイン中: 初期管理者（admin@vendor.example.com）")).toBeVisible();
    expect(screen.getByRole("button", { name: "ログアウト" })).toBeEnabled();
    expect(document.querySelectorAll("header")).toHaveLength(1);
    expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
    expect(headerBadgeRenderCount).toBe(1);

    const nav = screen.getByRole("navigation", { name: "ベンダーコンソール" });
    expect(within(nav).getByRole("link", { name: "法人管理" })).toHaveAttribute(
      "aria-current",
      "page",
    );

    // 子画面内のフォーム入力操作を行ってもヘッダーは再レンダリングされない。
    await user.type(screen.getByLabelText("作業メモ"), "テスト入力");
    expect(headerBadgeRenderCount).toBe(1);

    // ルートを切り替えてもヘッダーは再レンダリングされず、サイドバーのアクティブ表示のみ切り替わる。
    for (const [nextPath, nextTitle, activeLinkName] of [
      ["/vendor/users", "ベンダーアカウント管理", "ベンダー社員管理"],
      ["/vendor/corporations/relations", "法人間関係管理", "法人間関係"],
      ["/vendor/default-job-titles", "デフォルト職種・既定権限", "デフォルト職種・既定権限"],
      ["/vendor/stores", "店舗管理", "法人管理"],
      ["/vendor/data-successions", "データ承継", null],
    ] as const) {
      currentPathname = nextPath;
      view.rerender(
        <QueryProvider>
          <VendorConsoleShell>
            <InteractiveVendorChild label={nextTitle} />
          </VendorConsoleShell>
        </QueryProvider>,
      );

      expect(screen.getByRole("heading", { level: 1, name: nextTitle })).toBeVisible();
      expect(document.querySelectorAll("header")).toHaveLength(1);
      expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
      expect(headerBadgeRenderCount).toBe(1);

      const currentNav = screen.getByRole("navigation", { name: "ベンダーコンソール" });
      const activeLinks = within(currentNav)
        .getAllByRole("link")
        .filter((link) => link.getAttribute("aria-current") === "page")
        .map((link) => link.textContent);
      expect(activeLinks).toEqual(activeLinkName ? [activeLinkName] : []);
    }

    // サイドバーを折りたたんだ状態が、さらに別のルートへ遷移しても保持される。
    const closeButton = screen.getByRole("button", { name: "サイドメニューを閉じる" });
    expect(closeButton).toHaveAttribute("aria-expanded", "true");
    expect(closeButton).toHaveAttribute("aria-controls", nav.id);
    await user.click(closeButton);
    expect(
      screen.queryByRole("navigation", { name: "ベンダーコンソール" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "サイドメニューを開く" })).not.toHaveAttribute(
      "aria-controls",
    );
    const badgeCountAfterCollapse = headerBadgeRenderCount;

    currentPathname = "/vendor/corporations";
    view.rerender(
      <QueryProvider>
        <VendorConsoleShell>
          <InteractiveVendorChild label="法人管理" />
        </VendorConsoleShell>
      </QueryProvider>,
    );
    expect(
      screen.queryByRole("navigation", { name: "ベンダーコンソール" }),
    ).not.toBeInTheDocument();
    const openButton = screen.getByRole("button", { name: "サイドメニューを開く" });
    expect(openButton).toHaveAttribute("aria-expanded", "false");
    expect(openButton).not.toHaveAttribute("aria-controls");
    expect(headerBadgeRenderCount).toBe(badgeCountAfterCollapse);
  });

  it("未認証・別スコープ・パスワード強制変更対象の場合はヘッダーと本文を描画せずリダイレクトする", async () => {
    // 1. 未認証（/api/auth/me・/api/auth/refresh ともに 401）
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => {
      return Response.json({ error: { code: "UNAUTHORIZED", message: "未認証" } }, { status: 401 });
    });

    const view401 = render(
      <QueryProvider>
        <VendorConsoleShell>
          <div>保護コンテンツ</div>
        </VendorConsoleShell>
      </QueryProvider>,
    );
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/vendor/login");
    });
    await act(async () => {});
    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(document.querySelectorAll("header")).toHaveLength(0);
    expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
    expect(screen.queryByText("保護コンテンツ")).toBeNull();
    view401.unmount();

    // 2. 別スコープ（tenant）
    replaceMock.mockReset();
    vi.restoreAllMocks();
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      Response.json({
        ...vendorAdminUser,
        affiliation_type: "tenant",
        tenant_id: "corp-a",
        roles: ["tenant_admin"],
      }),
    );

    const viewTenant = render(
      <QueryProvider>
        <VendorConsoleShell>
          <div>保護コンテンツ</div>
        </VendorConsoleShell>
      </QueryProvider>,
    );
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/vendor/login");
    });
    expect(screen.queryByText("保護コンテンツ")).toBeNull();
    viewTenant.unmount();

    // 3. パスワード強制変更必須
    replaceMock.mockReset();
    vi.restoreAllMocks();
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      Response.json({ ...vendorAdminUser, must_change_password: true }),
    );

    render(
      <QueryProvider>
        <VendorConsoleShell>
          <div>保護コンテンツ</div>
        </VendorConsoleShell>
      </QueryProvider>,
    );
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/change-password?next=%2Fvendor%2Fcorporations");
    });
    expect(screen.queryByText("保護コンテンツ")).toBeNull();
  });

  it("500 等の非認証エラー時は /vendor/login へ誤遷移せず再試行UIを表示する", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      Response.json({ error: { code: "INTERNAL_ERROR", message: "障害" } }, { status: 500 }),
    );

    render(
      <QueryProvider>
        <VendorConsoleShell>
          <div>保護コンテンツ</div>
        </VendorConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByRole("button", { name: "再試行" })).toBeVisible();
    expect(replaceMock).not.toHaveBeenCalled();
    expect(screen.queryByText("保護コンテンツ")).toBeNull();
    expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
  });

  it("ログアウト実行中・401競合中もヘッダーを維持して二重遷移を防ぎ、失敗時解除とアラート閉鎖ができる", async () => {
    const user = userEvent.setup();
    const firstLogoutDeferred = Promise.withResolvers<Response>();
    const secondLogoutDeferred = Promise.withResolvers<Response>();
    let logoutAttempt = 0;
    let sessionRevoked: boolean = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        if (sessionRevoked) {
          return Response.json(
            { error: { code: "UNAUTHORIZED", message: "失効" } },
            { status: 401 },
          );
        }
        return Response.json(vendorAdminUser);
      }
      if (url.endsWith("/api/auth/refresh")) {
        return Response.json({ error: { code: "UNAUTHORIZED", message: "失効" } }, { status: 401 });
      }
      if (url.endsWith("/api/vendor/users")) {
        if (sessionRevoked) {
          return Response.json(
            { error: { code: "UNAUTHORIZED", message: "失効" } },
            { status: 401 },
          );
        }
        return Response.json({ items: [vendorAdminUser], total: 1 });
      }
      if (url.endsWith("/api/auth/logout")) {
        logoutAttempt += 1;
        return logoutAttempt === 1 ? firstLogoutDeferred.promise : secondLogoutDeferred.promise;
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <VendorConsoleShell>
          <GuardedChildWithQuery />
        </VendorConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByText("保護された子画面: 1件")).toBeVisible();

    // 1 回目のログアウトは 500 で失敗し、エラー表示後に閉じられる。
    await user.click(screen.getByRole("button", { name: "ログアウト" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "ログアウト中…" })).toBeDisabled();
    });
    expect(replaceMock).not.toHaveBeenCalled();

    firstLogoutDeferred.resolve(
      Response.json(
        { error: { code: "INTERNAL_ERROR", message: "ログアウト失敗" } },
        { status: 500 },
      ),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 500");
    expect(screen.getByRole("button", { name: "ログアウト" })).toBeEnabled();
    expect(replaceMock).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "ログアウトエラーを閉じる" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    // 2 回目のログアウト実行中にサーバー側 401 応答および useRedirectOnSessionExpiry 401 が発生しても競合しない。
    sessionRevoked = true;
    await user.click(screen.getByRole("button", { name: "ログアウト" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "ログアウト中…" })).toBeDisabled();
    });

    await user.click(screen.getByRole("button", { name: "直接API操作" }));
    expect(await screen.findByText("直接API状態: 失敗")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "店舗セッション401発火" }));
    await act(async () => {});

    expect(replaceMock).not.toHaveBeenCalled();
    expect(screen.getByText("ログイン中: 初期管理者（admin@vendor.example.com）")).toBeVisible();

    // ログアウト 204 完了でキャッシュが消えてもヘッダーは維持され、遷移は 1 回だけ呼ばれる。
    secondLogoutDeferred.resolve(new Response(null, { status: 204 }));
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/vendor/login");
    });
    await act(async () => {});
    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(screen.getByText("ログイン中: 初期管理者（admin@vendor.example.com）")).toBeVisible();
    expect(screen.queryByText("認証状態を確認中…")).not.toBeInTheDocument();
  });

  it("useScopeAuthGuard('vendor') で重複 /api/auth/me を抑止し、子クエリ 401 失効後も再取得せず 1 回だけ遷移する", async () => {
    const user = userEvent.setup();
    let meCallCount = 0;
    let failChildWith401: boolean = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        meCallCount += 1;
        return Response.json(vendorAdminUser);
      }
      if (url.endsWith("/api/auth/refresh")) {
        return Response.json({ error: { code: "UNAUTHORIZED", message: "失効" } }, { status: 401 });
      }
      if (url.endsWith("/api/vendor/users")) {
        if (failChildWith401) {
          return Response.json(
            { error: { code: "UNAUTHORIZED", message: "セッション切れ" } },
            { status: 401 },
          );
        }
        return Response.json({ items: [vendorAdminUser], total: 1 });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <VendorConsoleShell>
          <GuardedChildWithQuery />
        </VendorConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByText("保護された子画面: 1件")).toBeVisible();
    expect(meCallCount).toBe(1);
    expect(replaceMock).not.toHaveBeenCalled();

    failChildWith401 = true;
    await user.click(screen.getByRole("button", { name: "子リソース再取得" }));

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/vendor/login");
    });
    await act(async () => {});
    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(meCallCount).toBe(1);
    expect(screen.queryByText("保護された子画面: 1件")).not.toBeInTheDocument();
  });

  it("useRedirectOnSessionExpiry 単独の 401 でも VendorConsoleShell に委譲され、非開示かつ 1 回のみ遷移する", async () => {
    const user = userEvent.setup();
    let meCallCount = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        meCallCount += 1;
        return Response.json(vendorAdminUser);
      }
      if (url.endsWith("/api/vendor/users")) {
        return Response.json({ items: [vendorAdminUser], total: 1 });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <VendorConsoleShell>
          <GuardedChildWithQuery />
        </VendorConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByText("保護された子画面: 1件")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "店舗セッション401発火" }));

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/vendor/login");
    });
    await act(async () => {});
    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(meCallCount).toBe(1);
    expect(screen.queryByText("保護された子画面: 1件")).not.toBeInTheDocument();
  });

  it("直接 authApiRequest・useAppMutation の 401 失効で遷移し、初回 401 後の refresh 500 では誤遷移しない", async () => {
    const user = userEvent.setup();
    let failWith401: boolean = false;
    let refreshStatus = 401;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(vendorAdminUser);
      }
      if (url.endsWith("/api/auth/refresh")) {
        return Response.json(
          { error: { code: "INTERNAL_ERROR", message: "一時障害" } },
          { status: refreshStatus },
        );
      }
      if (url.endsWith("/api/vendor/users")) {
        if (failWith401) {
          return Response.json(
            { error: { code: "UNAUTHORIZED", message: "失効" } },
            { status: 401 },
          );
        }
        return Response.json({ items: [vendorAdminUser], total: 1 });
      }
      if (url.endsWith("/api/vendor/users/vendor-2/disable")) {
        return Response.json({ error: { code: "UNAUTHORIZED", message: "失効" } }, { status: 401 });
      }
      return Response.json({});
    });

    // 1. 初回 401 後の /api/auth/refresh が 500（非認証エラー）のときは /vendor/login へ誤遷移しない。
    const viewRefresh500 = render(
      <QueryProvider>
        <VendorConsoleShell>
          <GuardedChildWithQuery />
        </VendorConsoleShell>
      </QueryProvider>,
    );
    expect(await screen.findByText("保護された子画面: 1件")).toBeVisible();
    failWith401 = true;
    refreshStatus = 500;
    await user.click(screen.getByRole("button", { name: "直接API操作" }));
    expect(await screen.findByText("直接API状態: 失敗")).toBeVisible();
    await act(async () => {});
    expect(replaceMock).not.toHaveBeenCalled();
    expect(screen.getByText("保護された子画面: 1件")).toBeVisible();
    viewRefresh500.unmount();

    // 2. 直接 authApiRequest の 401 確定（refresh 401）で 1 回遷移し非開示になる。
    replaceMock.mockReset();
    failWith401 = false;
    refreshStatus = 401;
    const viewDirect = render(
      <QueryProvider>
        <VendorConsoleShell>
          <GuardedChildWithQuery />
        </VendorConsoleShell>
      </QueryProvider>,
    );
    expect(await screen.findByText("保護された子画面: 1件")).toBeVisible();
    failWith401 = true;
    await user.click(screen.getByRole("button", { name: "直接API操作" }));
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/vendor/login");
    });
    await act(async () => {});
    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("直接API状態: 失敗")).not.toBeInTheDocument();
    viewDirect.unmount();

    // 3. useAppMutation の 401 失効で 1 回遷移し非開示になる。
    replaceMock.mockReset();
    failWith401 = false;
    render(
      <QueryProvider>
        <VendorConsoleShell>
          <GuardedChildWithQuery />
        </VendorConsoleShell>
      </QueryProvider>,
    );
    expect(await screen.findByText("保護された子画面: 1件")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "ミューテーション操作" }));
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/vendor/login");
    });
    await act(async () => {});
    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("保護された子画面: 1件")).not.toBeInTheDocument();
  });
});

describe("resolveVendorActiveSection", () => {
  it("ベンダー配下の全ルートパスを正しいセクションへ対応付ける", () => {
    expect(resolveVendorActiveSection("/vendor/corporations")).toBe("corporations");
    expect(resolveVendorActiveSection("/vendor/corporations/new")).toBe("corporations");
    expect(resolveVendorActiveSection("/vendor/corporations/corp-1/edit")).toBe("corporations");
    expect(resolveVendorActiveSection("/vendor/corporations/corp-1/terminal-certificates")).toBe(
      "corporations",
    );
    expect(resolveVendorActiveSection("/vendor/stores")).toBe("corporations");
    expect(resolveVendorActiveSection("/vendor/stores/new")).toBe("corporations");
    expect(resolveVendorActiveSection("/vendor/stores/store-1/edit")).toBe("corporations");
    expect(resolveVendorActiveSection("/vendor/corporations/relations")).toBe("relations");
    expect(resolveVendorActiveSection("/vendor/corporations/relations/new")).toBe("relations");
    expect(resolveVendorActiveSection("/vendor/users")).toBe("users");
    expect(resolveVendorActiveSection("/vendor/users/user-1")).toBe("users");
    expect(resolveVendorActiveSection("/vendor/default-job-titles")).toBe("default-job-titles");
    expect(resolveVendorActiveSection("/vendor/facility-standards")).toBe("facility-standards");
    expect(resolveVendorActiveSection("/vendor/facility-standards/store-1")).toBe(
      "facility-standards",
    );
    expect(resolveVendorActiveSection("/vendor/periodic-reports")).toBe("periodic-reports");
    expect(resolveVendorActiveSection("/vendor/periodic-reports/report-1")).toBe(
      "periodic-reports",
    );
    expect(resolveVendorActiveSection("/vendor/pharmacist-notices")).toBe("pharmacist-notices");
    expect(resolveVendorActiveSection("/vendor/pharmacist-notices/notice-1")).toBe(
      "pharmacist-notices",
    );
    expect(resolveVendorActiveSection("/vendor/data-successions")).toBeUndefined();
    expect(resolveVendorActiveSection("/vendor/group-assessments")).toBeUndefined();
    expect(resolveVendorActiveSection("/vendor/reimbursement-master-rollouts")).toBeUndefined();
    expect(resolveVendorActiveSection("/vendor/retention-exports")).toBeUndefined();
    expect(resolveVendorActiveSection(null)).toBeUndefined();
  });
});
