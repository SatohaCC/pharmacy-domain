import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CorporationUsersList } from "@/features/corporations/CorporationUsersList";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { VendorTenantUserDetailContainer } from "./VendorTenantUserDetailContainer";
import { VendorTenantUsersContainer } from "./VendorTenantUsersContainer";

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

describe("TC-15: ベンダー3ルート遷移とパンくず", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
    currentSearch = "";
  });

  it("横断検索ルートでキーワード検索し、ユーザー詳細リンクとパンくずを表示する", async () => {
    const user = userEvent.setup();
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

    const searchRender = render(
      <QueryProvider>
        <VendorTenantUsersContainer />
      </QueryProvider>,
    );

    const link = await screen.findByRole("link", { name: "さくら 太郎（sakura-taro）" });
    expect(link).toHaveAttribute("href", "/vendor/corporations/corp-a/users/staff-1?from=search");

    await user.type(
      screen.getByLabelText("キーワード（氏名・ユーザーID・法人名・法人Key）"),
      "sakura",
    );
    await user.click(screen.getByRole("button", { name: "検索" }));
    searchRender.unmount();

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
    storeRouteRender.unmount();

    // ルート3: 横断検索経由のパンくず
    currentSearch = "from=search";
    render(
      <QueryProvider>
        <VendorTenantUserDetailContainer corporationId="corp-a" staffId="staff-1" />
      </QueryProvider>,
    );
    const breadcrumbNav = await screen.findByRole("navigation", { name: "パンくずリスト" });
    expect(within(breadcrumbNav).getByRole("link", { name: "法人ユーザー検索" })).toHaveAttribute(
      "href",
      "/vendor/tenant-users",
    );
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
