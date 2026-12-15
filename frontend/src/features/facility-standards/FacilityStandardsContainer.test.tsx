import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { FacilityStandardsContainer } from "./FacilityStandardsContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/tenant/facility-standards",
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

describe("FacilityStandardsContainer（アンマウント防止・一覧エラー表示）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("一覧読み込み中（isLoading）でもアンマウントされず店舗ID入力値を維持する", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(Response.json(tenantAuthUser));
      }
      return new Promise(() => {});
    });

    render(
      <QueryProvider>
        <FacilityStandardsContainer />
      </QueryProvider>,
    );

    const storeInput = await screen.findByRole("textbox", { name: "店舗ID" });
    await user.type(storeInput, "store-9");
    expect(storeInput).toHaveValue("store-9");
    expect(screen.getByText("施設基準を読み込み中…")).toBeVisible();
  });

  it("一覧取得エラーと mutation エラーが同時発生したとき両方を結合表示する", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      if (method === "GET") {
        return Response.json(
          { error: { code: "FORBIDDEN", message: "権限不足" } },
          { status: 403 },
        );
      }
      return Response.json({ error: { code: "CONFLICT", message: "登録競合" } }, { status: 409 });
    });

    render(
      <QueryProvider>
        <FacilityStandardsContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 403");
    await user.type(screen.getByRole("textbox", { name: "店舗ID" }), "store-1");
    await user.click(screen.getByRole("button", { name: "サマリーを登録する" }));

    await waitFor(() => {
      const alert = screen.getByRole("alert");
      expect(alert).toHaveTextContent("HTTP 409");
      expect(alert).toHaveTextContent("HTTP 403");
    });
  });
});
