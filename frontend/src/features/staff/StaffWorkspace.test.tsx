import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { StaffWorkspace } from "./StaffWorkspace";

const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
  }),
}));

describe("StaffWorkspace のアクセス制御と埋め込みログイン廃止", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
  });

  it("未認証（401）では埋め込みログインを表示せず /login?next=%2Ftenant%2Fstaff へ遷移する", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ code: "UNAUTHORIZED", detail: "unauthorized" }), {
        status: 401,
      }),
    );

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login?next=%2Ftenant%2Fstaff");
    });
    expect(screen.queryByRole("form", { name: "法人ログイン" })).not.toBeInTheDocument();
  });

  it("ベンダーセッションではスタッフ管理画面を表示せず /login?next=%2Ftenant%2Fstaff へ遷移する", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      Response.json({
        id: "vendor-1",
        email: "admin@vendor.example.com",
        login_id: null,
        display_name: "ベンダー管理者",
        affiliation_type: "vendor",
        tenant_id: null,
        roles: ["vendor_admin"],
        status: "active",
        created_at: "2026-11-26T00:00:00Z",
        updated_at: "2026-11-26T00:00:00Z",
      }),
    );

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login?next=%2Ftenant%2Fstaff");
    });
    expect(screen.queryByRole("heading", { name: "スタッフ登録" })).not.toBeInTheDocument();
  });
});
