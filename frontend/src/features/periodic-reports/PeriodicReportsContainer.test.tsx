import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PeriodicReportsContainer } from "./PeriodicReportsContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/tenant/periodic-reports",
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

describe("PeriodicReportsContainer（アンマウント防止・一覧エラー表示）", () => {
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
        <PeriodicReportsContainer />
      </QueryProvider>,
    );

    const storeInput = await screen.findByRole("textbox", { name: "店舗ID" });
    await user.type(storeInput, "store-9");
    expect(storeInput).toHaveValue("store-9");
    expect(screen.getByText("定期行政報告を読み込み中…")).toBeVisible();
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
      return Response.json({ error: { code: "CONFLICT", message: "作成競合" } }, { status: 409 });
    });

    render(
      <QueryProvider>
        <PeriodicReportsContainer />
      </QueryProvider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 403");
    await user.type(screen.getByRole("textbox", { name: "店舗ID" }), "store-1");
    await user.click(screen.getByRole("button", { name: "報告の下書きを作成する" }));

    await waitFor(() => {
      const alert = screen.getByRole("alert");
      expect(alert).toHaveTextContent("HTTP 409");
      expect(alert).toHaveTextContent("HTTP 403");
    });
  });
});

describe("PeriodicReportsContainer（ベンダー参照スコープ）", () => {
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

  const vendorReport = {
    id: "report-1",
    kind: "g_mis",
    status: "submitted",
    store_id: "store-1",
    target_period_start: "2025-04-01",
    target_period_end: "2026-03-31",
    submission_deadline: "2026-05-31",
    recipient: "地方厚生局",
    submission_copy_refs: ["gmis-copy-2026-05"],
    submitted_at: "2026-05-01T00:00:00Z",
    accepted_at: null,
    returned_at: null,
    return_reason: null,
    history: ["submitted"],
    is_accepted: false,
  };

  const vendorInspection = {
    id: "inspection-1",
    store_id: "store-1",
    target_period_start: "2026-04-01",
    target_period_end: "2026-06-30",
    inspected_at: "2026-07-01T00:00:00Z",
    inspected_by: "manager-1",
    guideline_ref: "医療安全管理指針2026",
    procedure_refs: ["手順書-01"],
    findings: ["手順書の周知不足"],
    items: [
      {
        item_code: "safety-01",
        item_name: "インシデント報告手順",
        result: "compliant",
        note: null,
      },
    ],
    has_non_compliance: false,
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
      if (url.includes("/api/vendor/periodic-reports/reports/report-1")) {
        return Response.json(vendorReport);
      }
      if (url.includes("/api/vendor/periodic-reports/reports")) {
        return Response.json({ items: [vendorReport], total: 1 });
      }
      if (url.includes("/api/vendor/periodic-reports/inspections")) {
        return Response.json({ items: [vendorInspection], total: 1 });
      }
      return Response.json({ error: { code: "NOT_FOUND", message: "not found" } }, { status: 404 });
    });

    render(
      <QueryProvider>
        <PeriodicReportsContainer scope="vendor" />
      </QueryProvider>,
    );

    expect(await screen.findByText(/種別: g_mis 状態: submitted/)).toBeVisible();
    expect(screen.getByText(/点検: 医療安全管理指針2026/)).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "報告の下書きを作成する" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "提出する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "受理を確認する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "差戻す" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "点検結果を記録する" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(await screen.findByText("提出先: 地方厚生局")).toBeVisible();

    // 店舗を変更したら選択中の詳細は残らない。
    await user.type(screen.getByRole("textbox", { name: "店舗ID" }), "2");
    expect(screen.queryByLabelText("定期行政報告の詳細")).not.toBeInTheDocument();

    expect(requestedUrls.some((url) => url.includes("/api/vendor/periodic-reports/reports"))).toBe(
      true,
    );
    expect(requestedUrls.some((url) => url.includes("/api/tenant/periodic-reports"))).toBe(false);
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
        <PeriodicReportsContainer scope="vendor" />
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
      if (url.includes("/api/vendor/periodic-reports/reports/report-1")) {
        return Response.json(
          { error: { code: "NOT_FOUND", message: "not found" } },
          { status: 404 },
        );
      }
      if (url.includes("/api/vendor/periodic-reports/reports")) {
        return Response.json({ items: [vendorReport], total: 1 });
      }
      if (url.includes("/api/vendor/periodic-reports/inspections")) {
        return Response.json({ items: [vendorInspection], total: 1 });
      }
      return Response.json({ error: { code: "NOT_FOUND", message: "not found" } }, { status: 404 });
    });

    render(
      <QueryProvider>
        <PeriodicReportsContainer scope="vendor" />
      </QueryProvider>,
    );

    expect(await screen.findByText(/種別: g_mis 状態: submitted/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 404");
  });
});
