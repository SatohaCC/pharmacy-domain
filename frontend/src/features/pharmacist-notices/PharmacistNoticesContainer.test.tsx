import { cleanup, render, screen } from "@testing-library/react";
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

describe("PharmacistNoticesContainer（アンマウント防止・一覧エラー表示）", () => {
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
        <PharmacistNoticesContainer />
      </QueryProvider>,
    );

    const storeInput = await screen.findByRole("textbox", { name: "店舗ID" });
    await user.type(storeInput, "store-9");
    expect(storeInput).toHaveValue("store-9");
    expect(screen.getByText("薬剤師異動届出を読み込み中…")).toBeVisible();
  });

  it("一覧取得がエラーを返した際にアラート表示される", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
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
