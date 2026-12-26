import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PharmacyRecognitionsContainer } from "./PharmacyRecognitionsContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/pharmacy-recognitions",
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

const store1 = {
  id: "store-1",
  name: "渋谷本店",
  pharmacy_name: "さくら薬局 渋谷本店",
  business_status: "open" as const,
  closed_store_view_enabled: false,
  access_mode: "full" as const,
  is_store_admin: true,
  permissions: [],
};

const store2 = {
  id: "store-2",
  name: "新宿支店",
  pharmacy_name: "さくら薬局 新宿支店",
  business_status: "open" as const,
  closed_store_view_enabled: false,
  access_mode: "full" as const,
  is_store_admin: false,
  permissions: [],
};

const sampleRecognition = {
  id: "recognition-1",
  store_id: "store-1",
  corporation_id: "corp-a",
  kind: "regional_partnership",
  authority: "都道府県知事",
  valid_from: "2026-04-01",
  valid_to: null,
  status: "application_pending",
  predecessor_id: null,
  recorded_at: "2026-04-01T00:00:00Z",
  evidence: null,
  recorded_by: "user-1",
};

function makeLanding(
  adminTier: "corporation_admin" | "corporation_viewer" | "store_admin",
  stores = [store1, store2],
) {
  return {
    admin_tier: adminTier,
    is_corporation_admin: adminTier === "corporation_admin",
    is_corporation_viewer: adminTier === "corporation_viewer",
    stores,
    recommended_route: "/tenant",
    empty_state_kind: "none" as const,
  };
}

function mockFetch(options: {
  user?: typeof baseTenantUser;
  adminTier?: "corporation_admin" | "corporation_viewer" | "store_admin";
  listItems?: (typeof sampleRecognition)[];
  listStatus?: number;
  requestedUrls: string[];
}) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = (init?.method ?? "GET").toUpperCase();
    options.requestedUrls.push(`${method} ${url}`);
    if (url.endsWith("/api/auth/me")) {
      return Response.json(options.user ?? baseTenantUser);
    }
    if (url.endsWith("/api/tenant/stores")) {
      return Response.json(makeLanding(options.adminTier ?? "corporation_admin"));
    }
    if (url.includes("/api/tenant/stores/") && url.includes("/pharmacy-recognitions")) {
      if (method === "GET") {
        const status = options.listStatus ?? 200;
        if (status !== 200) {
          return Response.json({ detail: "一覧を取得できません" }, { status });
        }
        const items = options.listItems ?? [];
        return Response.json({ items, total: items.length });
      }
      return Response.json(sampleRecognition, { status: 201 });
    }
    return Response.json({});
  });
}

describe("PharmacyRecognitionsContainer", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("法人管理者は管理者向け API 経路で登録する", async () => {
    const requestedUrls: string[] = [];
    mockFetch({ requestedUrls });
    const user = userEvent.setup();
    render(
      <QueryProvider>
        <PharmacyRecognitionsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 渋谷本店" }));
    await user.type(screen.getByRole("textbox", { name: "認定機関" }), "都道府県知事");
    await user.click(screen.getByRole("button", { name: "薬局認定を登録する" }));

    await vi.waitFor(() => {
      expect(
        requestedUrls.some(
          (requested) =>
            requested.startsWith("POST ") &&
            requested.endsWith("/api/tenant/stores/store-1/pharmacy-recognitions"),
        ),
      ).toBe(true);
    });
    expect(
      requestedUrls.some((requested) => requested.includes("/pharmacy-recognitions/store-admin")),
    ).toBe(false);
  });

  it("店舗管理者は管理対象店舗のみ選択でき店舗管理者向け API 経路で登録する", async () => {
    const requestedUrls: string[] = [];
    mockFetch({
      requestedUrls,
      user: { ...baseTenantUser, roles: [] },
      adminTier: "store_admin",
    });
    const user = userEvent.setup();
    render(
      <QueryProvider>
        <PharmacyRecognitionsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    expect(await screen.findByRole("option", { name: "さくら薬局 渋谷本店" })).toBeVisible();
    expect(screen.queryByRole("option", { name: "さくら薬局 新宿支店" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("option", { name: "さくら薬局 渋谷本店" }));
    await user.type(screen.getByRole("textbox", { name: "認定機関" }), "都道府県知事");
    await user.click(screen.getByRole("button", { name: "薬局認定を登録する" }));

    await vi.waitFor(() => {
      expect(
        requestedUrls.some(
          (requested) =>
            requested.startsWith("POST ") &&
            requested.endsWith("/api/tenant/stores/store-1/pharmacy-recognitions/store-admin"),
        ),
      ).toBe(true);
    });
  });

  it("法人一般者は閲覧専用で一覧を参照でき書込操作が表示されない", async () => {
    const requestedUrls: string[] = [];
    mockFetch({
      requestedUrls,
      user: { ...baseTenantUser, roles: ["tenant_viewer"] },
      adminTier: "corporation_viewer",
      listItems: [sampleRecognition],
    });
    const user = userEvent.setup();
    render(
      <QueryProvider>
        <PharmacyRecognitionsContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("閲覧専用モード")).toBeVisible();
    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 渋谷本店" }));
    expect(await screen.findByText(/認定区分: 地域連携薬局/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "薬局認定を登録する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "この認定を改訂する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "認定を確認する" })).not.toBeInTheDocument();
  });

  it("一覧の取得失敗を画面に表示する", async () => {
    const requestedUrls: string[] = [];
    mockFetch({ requestedUrls, listStatus: 403 });
    const user = userEvent.setup();
    render(
      <QueryProvider>
        <PharmacyRecognitionsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 渋谷本店" }));

    expect(await screen.findByRole("alert")).toBeVisible();
  });
});
