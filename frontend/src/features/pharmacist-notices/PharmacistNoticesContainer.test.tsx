import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PharmacistNoticesContainer } from "./PharmacistNoticesContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/tenant/pharmacist-notices",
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

const store1 = {
  id: "store-1",
  name: "店舗1",
  pharmacy_name: "さくら薬局 本店",
  business_status: "open" as const,
  closed_store_view_enabled: false,
  access_mode: "full" as const,
  is_store_admin: true,
  permissions: [],
};

const store2 = {
  id: "store-2",
  name: "店舗2",
  pharmacy_name: "さくら薬局 支店",
  business_status: "open" as const,
  closed_store_view_enabled: false,
  access_mode: "full" as const,
  is_store_admin: false,
  permissions: [],
};

const accounts = [
  {
    user_id: "user-pharm-1",
    staff_id: "staff-1",
    login_id: "pharm-1",
    family_name: "山田",
    given_name: "花子",
    active: true,
    admin_tier: "store_user" as const,
    is_corporation_admin: false,
    managed_store_ids: [],
    managed_stores: [],
    job_title_id: null,
    job_title_name: null,
    permissions: [],
  },
];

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

describe("PharmacistNoticesContainer（アンマウント防止・選択UI・権限境界）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("一覧読み込み中（isLoading）でもアンマウントされず店舗・スタッフ選択値を維持する", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(Response.json(tenantAuthUser));
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Promise.resolve(Response.json(makeLanding("corporation_admin", [store1])));
      }
      if (url.endsWith("/api/tenant/access/accounts")) {
        return Promise.resolve(Response.json(accounts));
      }
      return new Promise(() => {});
    });

    render(
      <QueryProvider>
        <PharmacistNoticesContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    const staffSelect = await screen.findByRole("combobox", { name: "対象スタッフ" });
    expect(screen.queryByRole("textbox", { name: "店舗ID" })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "スタッフID" })).not.toBeInTheDocument();

    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    await user.click(staffSelect);
    await user.click(await screen.findByRole("option", { name: "山田 花子（pharm-1）" }));

    expect(storeSelect).toHaveTextContent("さくら薬局 本店");
    expect(staffSelect).toHaveTextContent("山田 花子（pharm-1）");
    expect(screen.getByText("薬剤師異動届出を読み込み中…")).toBeVisible();
  });

  it("一覧取得がエラーを返した際にアラート表示される", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin", [store1]));
      }
      if (url.endsWith("/api/tenant/access/accounts")) {
        return Response.json(accounts);
      }
      return Response.json({ error: { code: "FORBIDDEN", message: "権限不足" } }, { status: 403 });
    });

    render(
      <QueryProvider>
        <PharmacistNoticesContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 403");
  });

  it("法人一般者では一覧・詳細を閲覧でき書込操作が表示されない", async () => {
    const user = userEvent.setup();
    const notice = {
      id: "notice-1",
      staff_id: "staff-1",
      store_id: "store-1",
      movement_kind: "transfer",
      recipient_kind: "regional_bureau",
      recipient: "地方厚生局",
      effective_date: "2026-04-01",
      submission_deadline: "2026-04-30",
      status: "submitted",
      submission_copy_refs: [],
      submitted_at: "2026-04-10T00:00:00Z",
      accepted_at: null,
      returned_at: null,
      return_reason: null,
      history: ["submitted"],
      is_accepted: false,
    };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...tenantAuthUser, roles: ["tenant_viewer"] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_viewer", [store1]));
      }
      if (url.endsWith("/api/tenant/access/accounts")) {
        return Response.json(accounts);
      }
      if (url.includes("/pharmacist-notices/notice-1")) {
        return Response.json(notice);
      }
      if (url.includes("/pharmacist-notices")) {
        return Response.json({ items: [notice], total: 1 });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <PharmacistNoticesContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("閲覧専用モード")).toBeVisible();
    expect(await screen.findByText(/提出先: 地方厚生局.*状態: submitted/)).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "届出の下書きを作成する" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "提出する" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(await screen.findByLabelText("薬剤師異動届出の詳細")).toBeVisible();
  });

  it("店舗管理者は管理対象店舗のみ選択でき、書込時に store-admin 経路を使用する", async () => {
    const user = userEvent.setup();
    const postedUrls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (method === "POST") {
        postedUrls.push(url);
        return Response.json(
          {
            id: "notice-1",
            staff_id: "staff-1",
            store_id: "store-1",
            movement_kind: "transfer",
            recipient_kind: "regional_bureau",
            recipient: "地方厚生局",
            effective_date: "2026-04-01",
            submission_deadline: "2026-04-30",
            status: "preparing",
            submission_copy_refs: [],
            submitted_at: null,
            accepted_at: null,
            returned_at: null,
            return_reason: null,
            history: [],
            is_accepted: false,
          },
          { status: 201 },
        );
      }
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...tenantAuthUser, roles: [] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("store_admin", [store1, store2]));
      }
      if (url.endsWith("/api/tenant/access/accounts")) {
        return Response.json(accounts);
      }
      return Response.json({ items: [], total: 0 });
    });

    render(
      <QueryProvider>
        <PharmacistNoticesContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    expect(await screen.findByRole("option", { name: "さくら薬局 本店" })).toBeVisible();
    expect(screen.queryByRole("option", { name: "さくら薬局 支店" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("option", { name: "さくら薬局 本店" }));

    const staffSelect = await screen.findByRole("combobox", { name: "対象スタッフ" });
    await user.click(staffSelect);
    await user.click(await screen.findByRole("option", { name: "山田 花子（pharm-1）" }));

    await user.click(screen.getByRole("button", { name: "届出の下書きを作成する" }));

    await waitFor(() => {
      expect(
        postedUrls.some((url) => url.includes("/api/tenant/pharmacist-notices/store-admin/drafts")),
      ).toBe(true);
    });
  });
});

describe("PharmacistNoticesContainer（ベンダー参照スコープ）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  const vendorAuthUser = {
    id: "vendor-1",
    email: "vendor@example.com",
    login_id: null,
    display_name: "ベンダー 管理者",
    affiliation_type: "vendor" as const,
    tenant_id: null,
    roles: ["vendor_admin"],
    status: "active" as const,
    must_change_password: false,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  };

  const vendorNotice = {
    id: "notice-bureau",
    staff_id: "staff-link-1",
    store_id: "store-1",
    movement_kind: "transfer",
    recipient_kind: "regional_bureau",
    recipient: "地方厚生局",
    effective_date: "2026-04-01",
    submission_deadline: "2026-04-30",
    status: "submitted",
    submission_copy_refs: ["bureau-copy-1"],
    submitted_at: "2026-04-10T00:00:00Z",
    accepted_at: null,
    returned_at: null,
    return_reason: null,
    history: ["submitted"],
    is_accepted: false,
  };

  it("ベンダーAPIのみを参照し書込操作を表示せず、詳細を取得できる", async () => {
    const user = userEvent.setup();
    const requestedUrls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      requestedUrls.push(url);
      if (url.endsWith("/api/auth/me")) {
        return Response.json(vendorAuthUser);
      }
      if (url.includes("/api/vendor/pharmacist-notices/notice-bureau")) {
        return Response.json(vendorNotice);
      }
      if (url.includes("/api/vendor/pharmacist-notices")) {
        return Response.json({ items: [vendorNotice], total: 1 });
      }
      return Response.json({ error: { code: "NOT_FOUND", message: "not found" } }, { status: 404 });
    });

    render(
      <QueryProvider>
        <PharmacistNoticesContainer scope="vendor" />
      </QueryProvider>,
    );

    expect(await screen.findByText(/提出先: 地方厚生局.*状態: submitted/)).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "届出の下書きを作成する" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "提出する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "受理を確認する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "差戻す" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(await screen.findByText("提出期限: 2026-04-30")).toBeVisible();

    // スタッフを変更したら選択中の詳細は残らない。
    await user.type(screen.getByRole("textbox", { name: "スタッフID" }), "2");
    expect(screen.queryByLabelText("薬剤師異動届出の詳細")).not.toBeInTheDocument();

    // 店舗を変更しても同様に残らない（詳細を開き直して確認する）。
    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(await screen.findByText("提出期限: 2026-04-30")).toBeVisible();
    await user.type(screen.getByRole("textbox", { name: "店舗ID" }), "2");
    expect(screen.queryByLabelText("薬剤師異動届出の詳細")).not.toBeInTheDocument();

    expect(requestedUrls.some((url) => url.includes("/api/vendor/pharmacist-notices"))).toBe(true);
    expect(requestedUrls.some((url) => url.includes("/api/tenant/pharmacist-notices"))).toBe(false);
  });

  it("ベンダー一覧取得エラーがアラート表示される", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(vendorAuthUser);
      }
      return Response.json({ error: { code: "FORBIDDEN", message: "権限不足" } }, { status: 403 });
    });

    render(
      <QueryProvider>
        <PharmacistNoticesContainer scope="vendor" />
      </QueryProvider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 403");
  });

  it("ベンダー詳細取得エラーがアラート表示される", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(vendorAuthUser);
      }
      if (url.includes("/api/vendor/pharmacist-notices/notice-bureau")) {
        return Response.json(
          { error: { code: "NOT_FOUND", message: "not found" } },
          { status: 404 },
        );
      }
      if (url.includes("/api/vendor/pharmacist-notices")) {
        return Response.json({ items: [vendorNotice], total: 1 });
      }
      return Response.json({ error: { code: "NOT_FOUND", message: "not found" } }, { status: 404 });
    });

    render(
      <QueryProvider>
        <PharmacistNoticesContainer scope="vendor" />
      </QueryProvider>,
    );

    expect(await screen.findByText(/提出先: 地方厚生局.*状態: submitted/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 404");
  });
});
