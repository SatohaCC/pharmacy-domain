import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { type RequiredAuthScope, useScopeAuthGuard } from "./useScopeAuthGuard";

const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/medication-history",
}));

function GuardHarness({ scope }: { scope: RequiredAuthScope }) {
  const auth = useScopeAuthGuard(scope);
  if (!auth.ready) {
    return <div>認証状態を確認中…</div>;
  }
  return <form aria-label="保護された業務フォーム">業務画面</form>;
}

const tenantUser = {
  id: "user-tenant-1",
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

const vendorUser = {
  ...tenantUser,
  id: "user-vendor-1",
  email: "admin@vendor.example.com",
  login_id: null,
  affiliation_type: "vendor" as const,
  tenant_id: null,
  roles: ["vendor_admin"],
};

describe("useScopeAuthGuard（Issue #525 AC-03）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
  });

  it("未認証（401）のとき tenant は /login、vendor は /vendor/login へ遷移しフォームを描画しない", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => {
      return Response.json({ error: { code: "UNAUTHORIZED", message: "未認証" } }, { status: 401 });
    });

    for (const [scope, expectedPath] of [
      ["tenant", "/login"],
      ["vendor", "/vendor/login"],
    ] as const) {
      replaceMock.mockReset();
      const view = render(
        <QueryProvider>
          <GuardHarness scope={scope} />
        </QueryProvider>,
      );

      await waitFor(() => {
        expect(replaceMock).toHaveBeenCalledWith(expectedPath);
      });
      expect(screen.queryByRole("form", { name: "保護された業務フォーム" })).toBeNull();
      view.unmount();
    }
  });

  it("スコープ不一致のとき適切なログイン画面へ遷移しフォームを描画しない", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => Response.json(vendorUser));

    render(
      <QueryProvider>
        <GuardHarness scope="tenant" />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
    expect(screen.queryByRole("form", { name: "保護された業務フォーム" })).toBeNull();
  });

  it("must_change_password=true のとき現在パスを next に付けて /change-password へ遷移しフォームを描画しない", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      Response.json({ ...tenantUser, must_change_password: true }),
    );

    render(
      <QueryProvider>
        <GuardHarness scope="tenant" />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith(
        "/change-password?next=%2Ftenant%2Fmedication-history",
      );
    });
    expect(screen.queryByRole("form", { name: "保護された業務フォーム" })).toBeNull();
  });

  it("非認証エラー（500）のときはログイン画面へ誤リダイレクトせずフォームも描画しない", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      Response.json({ error: { code: "INTERNAL_ERROR", message: "障害" } }, { status: 500 }),
    );

    render(
      <QueryProvider>
        <GuardHarness scope="tenant" />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("認証状態を確認中…")).toBeVisible();
    });
    // クエリ失敗確定後もリダイレクトされず、保護フォームも表示されない。
    await new Promise((resolve) => {
      setTimeout(resolve, 50);
    });
    expect(replaceMock).not.toHaveBeenCalled();
    expect(screen.queryByRole("form", { name: "保護された業務フォーム" })).toBeNull();
  });

  it("正規スコープかつパスワード変更不要のユーザーには業務フォームを描画する", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => Response.json(tenantUser));

    render(
      <QueryProvider>
        <GuardHarness scope="tenant" />
      </QueryProvider>,
    );

    expect(await screen.findByRole("form", { name: "保護された業務フォーム" })).toBeVisible();
    expect(replaceMock).not.toHaveBeenCalled();
  });
});
