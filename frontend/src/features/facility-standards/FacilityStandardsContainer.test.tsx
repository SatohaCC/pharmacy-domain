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

describe("FacilityStandardsContainer（アンマウント防止・選択UI・権限境界）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("一覧読み込み中（isLoading）でもアンマウントされず対象店舗の選択値を維持する", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(Response.json(tenantAuthUser));
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Promise.resolve(Response.json(makeLanding("corporation_admin", [store1])));
      }
      return new Promise(() => {});
    });

    render(
      <QueryProvider>
        <FacilityStandardsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    expect(screen.queryByRole("textbox", { name: "店舗ID" })).not.toBeInTheDocument();
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    expect(storeSelect).toHaveTextContent("さくら薬局 本店");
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
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_admin", [store1]));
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
    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    await user.click(screen.getByRole("button", { name: "サマリーを登録する" }));

    await waitFor(() => {
      const alert = screen.getByRole("alert");
      expect(alert).toHaveTextContent("HTTP 409");
      expect(alert).toHaveTextContent("HTTP 403");
    });
  });

  it("法人一般者では外部実績サマリー・評価・届出・詳細を閲覧でき書込操作が表示されない", async () => {
    const user = userEvent.setup();
    const summary = {
      id: "eps-1",
      store_id: "store-1",
      target_period_start: "2025-05-01",
      target_period_end: "2026-04-30",
      source_note: "譲受元月次実績",
      confirmed_at: "2026-04-01T00:00:00Z",
      summary_values: [],
    };
    const assessment = {
      id: "assess-1",
      store_id: "store-1",
      requirement_version_id: "req-r8-001",
      result: "indeterminate",
      assessed_at: "2026-04-02T00:00:00Z",
      assessed_by: "manager-1",
      reasons: [],
      evidence_refs: [],
      external_summary_id: null,
      group_assessment_id: null,
      verified_evidence_ids: [],
      effective_for_billing: false,
    };
    const notification = {
      id: "notif-1",
      kind: "new",
      status: "submitted",
      store_id: "store-1",
      requirement_version_id: "req-r8-001",
      assessment_id: "assess-1",
      evidence_refs: [],
      applicable_from: "2026-05-01",
      applicable_to: null,
      submitted_at: "2026-04-10T00:00:00Z",
      confirmed_at: null,
      withdrawn_at: null,
      history: ["submitted"],
      effective_for_billing: false,
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...tenantAuthUser, roles: ["tenant_viewer"] });
      }
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json(makeLanding("corporation_viewer", [store1]));
      }
      if (url.includes("/external-summaries")) {
        return Response.json([summary]);
      }
      if (url.includes("/notifications/notif-1")) {
        return Response.json(notification);
      }
      if (url.includes("/notifications")) {
        return Response.json({ items: [notification], total: 1 });
      }
      if (url.includes("/assessments")) {
        return Response.json({ items: [assessment], total: 1 });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <FacilityStandardsContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("閲覧専用モード")).toBeVisible();
    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    await user.click(await screen.findByRole("option", { name: "さくら薬局 本店" }));
    expect(await screen.findByText(/譲受元月次実績/)).toBeVisible();
    expect(await screen.findByText(/判定: indeterminate（判定不能）/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "サマリーを登録する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "評価を実行する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "提出する" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(await screen.findByLabelText("行政届出の詳細")).toBeVisible();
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
            id: "eps-1",
            store_id: "store-1",
            target_period_start: "2025-05-01",
            target_period_end: "2026-04-30",
            source_note: "担当店舗実績",
            confirmed_at: "2026-04-01T00:00:00Z",
            summary_values: [],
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
      if (url.includes("/external-summaries")) {
        return Response.json([]);
      }
      return Response.json({ items: [], total: 0 });
    });

    render(
      <QueryProvider>
        <FacilityStandardsContainer />
      </QueryProvider>,
    );

    const storeSelect = await screen.findByRole("combobox", { name: "対象店舗" });
    await user.click(storeSelect);
    expect(await screen.findByRole("option", { name: "さくら薬局 本店" })).toBeVisible();
    expect(screen.queryByRole("option", { name: "さくら薬局 支店" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("option", { name: "さくら薬局 本店" }));
    await user.type(screen.getByRole("textbox", { name: "出典メモ" }), "担当店舗実績");
    await user.click(screen.getByRole("button", { name: "サマリーを登録する" }));

    await waitFor(() => {
      expect(
        postedUrls.some((url) =>
          url.includes("/api/tenant/facility-standards/store-admin/external-summaries"),
        ),
      ).toBe(true);
    });
  });
});

describe("FacilityStandardsContainer（ベンダー参照スコープ）", () => {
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

  const vendorAssessment = {
    id: "assess-1",
    store_id: "store-1",
    requirement_version_id: "req-r8-001",
    result: "indeterminate",
    assessed_at: "2026-04-02T00:00:00Z",
    assessed_by: "manager-1",
    reasons: ["外部実績の根拠が未確認"],
    evidence_refs: [],
    external_summary_id: null,
    group_assessment_id: null,
    verified_evidence_ids: [],
    effective_for_billing: false,
  };

  const vendorNotification = {
    id: "notif-1",
    kind: "new",
    status: "submitted",
    store_id: "store-1",
    requirement_version_id: "req-r8-001",
    assessment_id: "assess-1",
    evidence_refs: ["ledger-2026-04"],
    applicable_from: "2026-05-01",
    applicable_to: null,
    submitted_at: "2026-04-10T00:00:00Z",
    confirmed_at: null,
    withdrawn_at: null,
    history: ["submitted"],
    effective_for_billing: false,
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
      if (url.includes("/api/vendor/facility-standards/assessments")) {
        return Response.json({ items: [vendorAssessment], total: 1 });
      }
      if (url.includes("/api/vendor/facility-standards/notifications/notif-1")) {
        return Response.json(vendorNotification);
      }
      if (url.includes("/api/vendor/facility-standards/notifications")) {
        return Response.json({ items: [vendorNotification], total: 1 });
      }
      return Response.json({ error: { code: "NOT_FOUND", message: "not found" } }, { status: 404 });
    });

    render(
      <QueryProvider>
        <FacilityStandardsContainer scope="vendor" />
      </QueryProvider>,
    );

    expect(await screen.findByText(/判定: indeterminate（判定不能）/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "サマリーを登録する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "評価を実行する" })).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "届出の下書きを作成する" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "提出する" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(await screen.findByText("種別: new")).toBeVisible();

    // 店舗を変更したら選択中の詳細は残らない。
    await user.type(screen.getByRole("textbox", { name: "店舗ID" }), "2");
    expect(screen.queryByLabelText("行政届出の詳細")).not.toBeInTheDocument();

    expect(
      requestedUrls.some((url) => url.includes("/api/vendor/facility-standards/assessments")),
    ).toBe(true);
    expect(requestedUrls.some((url) => url.includes("/api/tenant/facility-standards"))).toBe(false);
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
        <FacilityStandardsContainer scope="vendor" />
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
      if (url.includes("/api/vendor/facility-standards/assessments")) {
        return Response.json({ items: [vendorAssessment], total: 1 });
      }
      if (url.includes("/api/vendor/facility-standards/notifications/notif-1")) {
        return Response.json(
          { error: { code: "NOT_FOUND", message: "not found" } },
          { status: 404 },
        );
      }
      if (url.includes("/api/vendor/facility-standards/notifications")) {
        return Response.json({ items: [vendorNotification], total: 1 });
      }
      return Response.json({ error: { code: "NOT_FOUND", message: "not found" } }, { status: 404 });
    });

    render(
      <QueryProvider>
        <FacilityStandardsContainer scope="vendor" />
      </QueryProvider>,
    );

    expect(await screen.findByText(/判定: indeterminate（判定不能）/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 404");
  });
});
