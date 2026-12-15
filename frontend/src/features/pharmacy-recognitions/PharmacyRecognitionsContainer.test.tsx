import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TenantAccountAccess } from "@/features/staff/api";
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
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

const baseAccess: TenantAccountAccess = {
  user_id: "user-1",
  staff_id: "staff-1",
  login_id: "corp-user-01",
  family_name: "法人",
  given_name: "太郎",
  active: true,
  admin_tier: "corporation_admin",
  is_corporation_admin: true,
  managed_store_ids: [],
  managed_stores: [],
  job_title_id: null,
  job_title_name: null,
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

function mockFetch(options: {
  access?: TenantAccountAccess;
  listStatus?: number;
  requestedUrls: string[];
}) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = (init?.method ?? "GET").toUpperCase();
    options.requestedUrls.push(`${method} ${url}`);
    if (url.endsWith("/api/auth/me")) {
      return Response.json(baseTenantUser);
    }
    if (url.endsWith("/api/tenant/access/me")) {
      return Response.json(options.access ?? baseAccess);
    }
    if (url.includes("/api/tenant/stores/") && url.includes("/pharmacy-recognitions")) {
      if (method === "GET") {
        const status = options.listStatus ?? 200;
        if (status !== 200) {
          return Response.json({ detail: "一覧を取得できません" }, { status });
        }
        return Response.json({ items: [], total: 0 });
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

    await user.type(await screen.findByRole("textbox", { name: "店舗ID" }), "store-1");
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

  it("店舗管理者は店舗管理者向け API 経路で登録する", async () => {
    const requestedUrls: string[] = [];
    mockFetch({
      requestedUrls,
      access: {
        ...baseAccess,
        admin_tier: "store_admin",
        is_corporation_admin: false,
        managed_store_ids: ["store-1"],
        managed_stores: [{ id: "store-1", name: "渋谷本店" }],
      },
    });
    const user = userEvent.setup();
    render(
      <QueryProvider>
        <PharmacyRecognitionsContainer />
      </QueryProvider>,
    );

    await user.type(await screen.findByRole("textbox", { name: "店舗ID" }), "store-1");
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

  it("一覧の取得失敗を画面に表示する", async () => {
    const requestedUrls: string[] = [];
    mockFetch({ requestedUrls, listStatus: 403 });
    const user = userEvent.setup();
    render(
      <QueryProvider>
        <PharmacyRecognitionsContainer />
      </QueryProvider>,
    );

    await user.type(await screen.findByRole("textbox", { name: "店舗ID" }), "store-1");

    expect(await screen.findByRole("alert")).toBeVisible();
  });
});
