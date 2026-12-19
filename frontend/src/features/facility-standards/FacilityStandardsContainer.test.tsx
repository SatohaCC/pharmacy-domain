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
