import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { AUTH_LAST_REFRESH_KEY } from "./api";
import { LoginContainer } from "./LoginContainer";
import { VendorUsersContainer } from "./VendorUsersContainer";

const replaceMock = vi.fn();
const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: pushMock,
  }),
}));

const sampleAdmin = {
  id: "admin-1",
  email: "admin@vendor.example.com",
  display_name: "初期管理者",
  affiliation_type: "vendor" as const,
  tenant_id: null,
  roles: ["vendor_admin" as const],
  status: "active" as const,
  created_at: "2026-11-26T00:00:00Z",
  updated_at: "2026-11-26T00:00:00Z",
};

describe("VendorUsersContainer / LoginContainer 認証キャッシュ制御", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    globalThis.localStorage.removeItem(AUTH_LAST_REFRESH_KEY);
    replaceMock.mockReset();
    pushMock.mockReset();
  });

  it.each([
    { user: sampleAdmin, redirects: ["/vendor/corporations"] },
    {
      user: {
        ...sampleAdmin,
        affiliation_type: "tenant",
        tenant_id: "tenant-1",
        roles: ["pharmacist"],
      },
      redirects: [],
    },
  ])(
    "認証確認中はフォームを表示せず、$user.affiliation_type の確認結果に応じて表示を切り替える",
    async ({ user, redirects }) => {
      const response = Promise.withResolvers<Response>();
      vi.spyOn(globalThis, "fetch").mockReturnValue(response.promise);

      render(
        <QueryProvider>
          <LoginContainer />
        </QueryProvider>,
      );

      const loginHeading = { name: "システムベンダーログイン" };
      expect(screen.queryByRole("heading", loginHeading)).not.toBeInTheDocument();
      response.resolve(Response.json(user));

      await waitFor(() => {
        expect(replaceMock.mock.calls.flat()).toEqual(redirects);
        expect(Boolean(screen.queryByRole("heading", loginHeading))).toBe(redirects.length === 0);
      });
    },
  );

  it("アクセストークンの更新中もフォームを表示せず、更新後に法人管理画面へ遷移する", async () => {
    const refresh = Promise.withResolvers<Response>();
    const fetch = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response(null, { status: 401 }))
      .mockReturnValueOnce(refresh.promise)
      .mockResolvedValueOnce(Response.json(sampleAdmin));

    render(
      <QueryProvider>
        <LoginContainer />
      </QueryProvider>,
    );

    await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/auth/refresh", expect.anything()));
    const loginHeading = { name: "システムベンダーログイン" };
    expect(screen.queryByRole("heading", loginHeading)).not.toBeInTheDocument();
    refresh.resolve(
      Response.json({
        user: sampleAdmin,
        access_token_expires_in_seconds: 1800,
        refresh_token_expires_in_seconds: 28800,
      }),
    );

    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/vendor/corporations"));
    expect(screen.queryByRole("heading", loginHeading)).not.toBeInTheDocument();
  });

  it("キャッシュ済みユーザーがあっても /api/auth/me 再取得が401なら /vendor/login へ遷移し戻らない", async () => {
    let meCalls = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/auth/me") {
        meCalls += 1;
        if (meCalls === 1) {
          return new Response(JSON.stringify(sampleAdmin), { status: 200 });
        }
        return new Response(JSON.stringify({ code: "REFRESH_TOKEN_REVOKED", detail: "revoked" }), {
          status: 401,
        });
      }
      if (url === "/api/auth/refresh") {
        return new Response(JSON.stringify({ code: "REFRESH_TOKEN_REVOKED", detail: "revoked" }), {
          status: 401,
        });
      }
      return new Response(JSON.stringify({ items: [sampleAdmin], total: 1 }), { status: 200 });
    });

    const firstRender = render(
      <QueryProvider>
        <VendorUsersContainer />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "ベンダーアカウント管理" })).toBeVisible();
    });
    firstRender.unmount();

    const sharedTree = render(
      <QueryProvider>
        <VendorUsersContainer />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/vendor/login");
    });
    sharedTree.unmount();

    replaceMock.mockReset();
    render(
      <QueryProvider>
        <LoginContainer />
      </QueryProvider>,
    );
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "システムベンダーログイン" })).toBeVisible();
    });
    expect(replaceMock).not.toHaveBeenCalledWith("/vendor/corporations");
  });

  it("503 のような一過性エラー時はキャッシュ済みユーザーで画面を維持し /vendor/login へ遷移しない", async () => {
    let meCalls = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/auth/me") {
        meCalls += 1;
        if (meCalls === 1) {
          return new Response(JSON.stringify(sampleAdmin), { status: 200 });
        }
        return new Response(JSON.stringify({ detail: "temporary unavailable" }), { status: 503 });
      }
      return new Response(JSON.stringify({ items: [sampleAdmin], total: 1 }), { status: 200 });
    });

    const view = render(
      <QueryProvider>
        <VendorUsersContainer />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "ベンダーアカウント管理" })).toBeVisible();
    });

    view.rerender(
      <QueryProvider>
        <VendorUsersContainer key="remounted" />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(meCalls).toBeGreaterThanOrEqual(2);
    });
    expect(screen.getByRole("heading", { name: "ベンダーアカウント管理" })).toBeVisible();
    expect(replaceMock).not.toHaveBeenCalledWith("/vendor/login");
  });
});
