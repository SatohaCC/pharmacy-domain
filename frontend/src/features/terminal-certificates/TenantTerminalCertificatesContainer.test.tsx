import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TenantConsoleShell } from "@/features/tenant-home/TenantConsoleShell";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { TenantTerminalCertificatesContainer } from "./TenantTerminalCertificatesContainer";

const replaceMock = vi.fn();
const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: pushMock,
  }),
  usePathname: () => "/tenant/corporation/terminal-certificates",
  useSearchParams: () => new URLSearchParams(),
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
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

describe("TenantTerminalCertificatesContainer", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
    pushMock.mockReset();
  });

  it("認証確認のローディング中も main#main-content が 1 つだけ描画される", () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => new Promise(() => {}));

    render(
      <QueryProvider>
        <TenantTerminalCertificatesContainer />
      </QueryProvider>,
    );

    expect(screen.getByText("認証状態を確認中…")).toBeVisible();
    expect(document.querySelectorAll("main")).toHaveLength(1);
    expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
  });

  it("法人管理者には法人管理メニューと証明書管理画面が表示され、main#main-content が 1 つだけになる", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, roles: ["tenant_admin"] });
      }
      if (url.includes("/terminal-certificates")) {
        return Response.json({ items: [] });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantTerminalCertificatesContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { name: "端末証明書管理" })).toBeVisible();
    const nav = screen.getByRole("navigation", { name: "法人・店舗管理メニュー" });
    expect(within(nav).getByRole("link", { name: "管理ホーム" })).toBeVisible();
    expect(within(nav).getByRole("link", { name: "自法人情報" })).toBeVisible();
    expect(within(nav).getByRole("link", { name: "監査・不審アクセス" })).toBeVisible();
    expect(screen.queryByText("法人管理者のみ操作できます")).toBeNull();
    expect(document.querySelectorAll("main")).toHaveLength(1);
    expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
  });

  it("法人一般者（tenant_viewer）には法人管理メニューと閲覧制限メッセージが表示され、main#main-content が 1 つだけになる", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, roles: ["tenant_viewer"] });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantTerminalCertificatesContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("法人管理者のみ操作できます")).toBeVisible();
    const nav = screen.getByRole("navigation", { name: "法人・店舗管理メニュー" });
    expect(within(nav).getByRole("link", { name: "管理ホーム" })).toBeVisible();
    expect(within(nav).getByRole("link", { name: "自法人情報" })).toBeVisible();
    expect(within(nav).getByRole("link", { name: "監査・不審アクセス" })).toBeVisible();
    expect(
      fetchSpy.mock.calls.some(([input]) => {
        const url =
          typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
        return url.includes("/terminal-certificates");
      }),
    ).toBe(false);
    expect(document.querySelectorAll("main")).toHaveLength(1);
    expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
  });

  it("一般スタッフには管理メニューを表示せず、閲覧制限メッセージと単一 main#main-content を表示する", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, roles: [] });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantTerminalCertificatesContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("法人管理者のみ操作できます")).toBeVisible();
    expect(screen.queryByRole("navigation", { name: "法人・店舗管理メニュー" })).toBeNull();
    expect(document.querySelectorAll("main")).toHaveLength(1);
    expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
  });

  it("店舗管理者は永続シェル配下で法人管理メニューを表示せず担当可能な7項目のみ表示する", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...baseTenantUser, roles: [] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "store_admin",
          is_corporation_admin: false,
          is_corporation_viewer: false,
          stores: [],
          recommended_route: "/tenant/manage/stores",
          empty_state_kind: "none",
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <TenantConsoleShell>
          <TenantTerminalCertificatesContainer />
        </TenantConsoleShell>
      </QueryProvider>,
    );

    expect(await screen.findByText("法人管理者のみ操作できます")).toBeVisible();
    const nav = screen.getByRole("navigation", { name: "法人・店舗管理メニュー" });
    expect(within(nav).queryByRole("link", { name: "管理ホーム" })).toBeNull();
    expect(within(nav).queryByRole("link", { name: "自法人情報" })).toBeNull();
    expect(within(nav).queryByRole("link", { name: "監査・不審アクセス" })).toBeNull();
    expect(within(nav).queryByRole("link", { name: "端末証明書管理" })).toBeNull();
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
    expect(document.querySelectorAll("main")).toHaveLength(1);
    expect(document.querySelectorAll("main#main-content")).toHaveLength(1);
  });
});
