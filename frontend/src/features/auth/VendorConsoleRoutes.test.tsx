import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CorporationUsersList } from "@/features/corporations/CorporationUsersList";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { VendorTenantUserDetailContainer } from "./VendorTenantUserDetailContainer";

const replaceMock = vi.fn();
let currentSearch = "";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
  }),
  useSearchParams: () => new URLSearchParams(currentSearch),
}));

const vendorUser = {
  id: "vendor-1",
  email: "admin@vendor.example.com",
  login_id: null,
  display_name: "ベンダー管理者",
  affiliation_type: "vendor" as const,
  tenant_id: null,
  roles: ["vendor_admin" as const],
  status: "active" as const,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

describe("ベンダー法人配下ユーザー詳細遷移とパンくず", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
    currentSearch = "";
  });

  it("店舗経由・法人経由のパンくずを表示し、ナビゲーションに法人ユーザー検索を含めない", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(vendorUser);
      if (url.includes("/api/vendor/tenant-users")) {
        return Response.json([
          {
            staff_id: "staff-1",
            user_id: "u-1",
            corporation_id: "corp-a",
            corporation_name: "株式会社さくら薬局",
            corporation_key: "SAKR01",
            login_id: "sakura-taro",
            email: null,
            family_name: "さくら",
            given_name: "太郎",
            active: true,
            valid_until: null,
            store_ids: ["store-1"],
          },
        ]);
      }
      if (url.includes("/api/corporations/corp-a")) {
        return Response.json({
          id: "corp-a",
          corporation_key: "SAKR01",
          category: "corporation",
          name: "株式会社さくら薬局",
          representative_name: "佐藤 一郎",
          corporate_number: "1234567890123",
          address: "東京都",
          status: "active",
          usage_status: "active",
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
        });
      }
      return Response.json({});
    });

    // ルート1: 店舗経由のパンくず
    currentSearch = "from=store&storeId=store-1&storeName=さくら本店";
    const storeRouteRender = render(
      <QueryProvider>
        <VendorTenantUserDetailContainer corporationId="corp-a" staffId="staff-1" />
      </QueryProvider>,
    );
    expect(await screen.findByRole("link", { name: "さくら本店" })).toHaveAttribute(
      "href",
      "/vendor/stores/store-1/edit",
    );
    expect(await screen.findByText("到達元店舗: さくら本店（store-1）")).toBeVisible();
    const nav = screen.getByRole("navigation", { name: "ベンダーコンソール" });
    expect(within(nav).queryByRole("link", { name: "法人ユーザー検索" })).toBeNull();
    storeRouteRender.unmount();

    // ルート2: 法人経由のパンくず
    currentSearch = "";
    render(
      <QueryProvider>
        <VendorTenantUserDetailContainer corporationId="corp-a" staffId="staff-1" />
      </QueryProvider>,
    );
    const breadcrumbNav = await screen.findByRole("navigation", { name: "パンくずリスト" });
    expect(
      await within(breadcrumbNav).findByRole("link", { name: "株式会社さくら薬局" }),
    ).toHaveAttribute("href", "/vendor/corporations/corp-a/edit");
  });

  it("TC-11: 法人またはスタッフを切り替えると配属履歴と未保存の操作を持ち越さない", async () => {
    const history = (label: string) => ({
      id: "assignment-1",
      category: "regular",
      store_id: "store-1",
      store_name: label,
      valid_from: "2025-01-01",
      valid_to: null,
      effective_valid_to: null,
      cancelled: false,
      revision_count: 1,
      recorded_at: "2025-01-01T00:00:00Z",
      recorded_by: "vendor-1",
    });
    const entries = {
      "/api/vendor/corporations/corp-a/staff/staff-1/assignments/history": history("A法人の店舗"),
      "/api/vendor/corporations/corp-b/staff/staff-1/assignments/history": history("B法人の店舗"),
      "/api/vendor/corporations/corp-b/staff/staff-2/assignments/history":
        history("別スタッフの店舗"),
    };
    const appointmentResponse = Promise.withResolvers<Response>();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/auth/me") return Response.json(vendorUser);
      if (url.pathname === "/api/vendor/tenant-users") {
        const corporationId = url.searchParams.get("corporation_id");
        return Response.json(
          ["staff-1", "staff-2"].map((id) => ({
            staff_id: id,
            user_id: `user-${id}`,
            corporation_id: corporationId,
            corporation_name: corporationId,
            corporation_key: corporationId === "corp-a" ? "CORPA1" : "CORPB1",
            login_id: id,
            email: null,
            family_name: corporationId,
            given_name: id,
            active: true,
            valid_until: null,
            store_ids: [],
          })),
        );
      }
      if (url.pathname === "/api/vendor/corporations/corp-a/staff/staff-1/appointments/history") {
        return appointmentResponse.promise;
      }
      const entry = entries[url.pathname as keyof typeof entries];
      if (entry) return Response.json([entry]);
      return Response.json([]);
    });
    const user = userEvent.setup();
    const wrapper = ({ children }: { children: React.ReactNode }) => (
      <QueryProvider>{children}</QueryProvider>
    );
    const { rerender } = render(
      <VendorTenantUserDetailContainer corporationId="corp-b" staffId="staff-2" />,
      { wrapper },
    );

    const openHistory = async () => {
      await user.click(await screen.findByRole("tab", { name: "配属履歴" }));
      return within(screen.getByRole("tabpanel", { name: "配属履歴" }));
    };
    expect(await (await openHistory()).findByText("別スタッフの店舗")).toBeVisible();
    rerender(<VendorTenantUserDetailContainer corporationId="corp-b" staffId="staff-1" />);
    expect(await (await openHistory()).findByText("B法人の店舗")).toBeVisible();
    rerender(<VendorTenantUserDetailContainer corporationId="corp-a" staffId="staff-1" />);

    let panel = await openHistory();
    const row = await panel.findByRole("row", { name: /A法人の店舗/ });
    expect(panel.getByText("管理薬剤師の就任歴を読み込み中…")).toBeVisible();
    expect(panel.queryByText("管理薬剤師の就任歴はありません。")).not.toBeInTheDocument();
    appointmentResponse.resolve(Response.json({}, { status: 500 }));
    expect(await panel.findByText("管理薬剤師の就任歴を取得できませんでした。")).toBeVisible();
    expect(panel.queryByText("管理薬剤師の就任歴はありません。")).not.toBeInTheDocument();
    await user.click(within(row).getByRole("button", { name: "配属を取り消す" }));
    expect(panel.getByRole("button", { name: "取消を確定する" })).toBeVisible();

    rerender(<VendorTenantUserDetailContainer corporationId="corp-b" staffId="staff-1" />);

    expect(screen.getByRole("tab", { name: "所属・店舗設定" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.queryByText(/A法人の店舗/)).not.toBeInTheDocument();
    panel = await openHistory();
    expect(await panel.findByText("B法人の店舗")).toBeVisible();
    expect(panel.queryByRole("button", { name: "取消を確定する" })).not.toBeInTheDocument();
    expect(panel.queryByText(/雇用契約/)).not.toBeInTheDocument();
    await user.click(panel.getByRole("button", { name: "配属を登録" }));
    expect(panel.getByRole("button", { name: "登録を保存" })).toBeVisible();

    rerender(<VendorTenantUserDetailContainer corporationId="corp-b" staffId="staff-2" />);

    panel = await openHistory();
    expect(await panel.findByText("別スタッフの店舗")).toBeVisible();
    expect(panel.queryByText("B法人の店舗")).not.toBeInTheDocument();
    expect(panel.queryByRole("button", { name: "登録を保存" })).not.toBeInTheDocument();
  });

  it("CorporationUsersList は refreshToken 更新時に法人ユーザー一覧を再取得する", async () => {
    let callCount = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/vendor/corporations/corp-a/staff")) {
        callCount += 1;
        return Response.json(
          callCount === 1
            ? [
                {
                  id: "staff-1",
                  user_id: "u-1",
                  family_name: "既存",
                  given_name: "太郎",
                  contact: null,
                  active: true,
                  valid_until: null,
                },
              ]
            : [
                {
                  id: "staff-1",
                  user_id: "u-1",
                  family_name: "既存",
                  given_name: "太郎",
                  contact: null,
                  active: true,
                  valid_until: null,
                },
                {
                  id: "staff-2",
                  user_id: "u-2",
                  family_name: "新規",
                  given_name: "花子",
                  contact: null,
                  active: true,
                  valid_until: null,
                },
              ],
        );
      }
      return Response.json({});
    });

    const queryWrapper = ({ children }: { children: React.ReactNode }) => (
      <QueryProvider>{children}</QueryProvider>
    );
    const { rerender } = render(<CorporationUsersList corporationId="corp-a" refreshToken={0} />, {
      wrapper: queryWrapper,
    });

    expect(await screen.findByRole("link", { name: "既存 太郎（有効）" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "新規 花子（有効）" })).not.toBeInTheDocument();

    rerender(<CorporationUsersList corporationId="corp-a" refreshToken={1} />);
    expect(await screen.findByRole("link", { name: "新規 花子（有効）" })).toBeVisible();
  });
});
