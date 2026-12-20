import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import type { Qualification, StaffAppointment, StaffRelation, TenantAccountAccess } from "../api";
import { TenantUserDetailContainer } from "../TenantUserDetailContainer";
import { UserDetailTwoPane } from "./UserDetailTwoPane";

const navState = vi.hoisted(() => ({ search: "" }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  useSearchParams: () => new URLSearchParams(navState.search),
}));

type RecordedRequest = {
  method: string;
  pathname: string;
  searchParams: URLSearchParams;
  body: Record<string, unknown> | null;
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function stubFetch(
  handler: (req: RecordedRequest) => Response | Promise<Response>,
): RecordedRequest[] {
  const requests: RecordedRequest[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const rawUrl =
      typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const url = new URL(rawUrl, "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    const body =
      typeof init?.body === "string" && init.body.trim()
        ? (JSON.parse(init.body) as Record<string, unknown>)
        : null;
    const req: RecordedRequest = {
      method,
      pathname: url.pathname,
      searchParams: url.searchParams,
      body,
    };
    if (req.method === "GET" && req.pathname.endsWith("/professional-development")) {
      return jsonResponse([]);
    }
    if (req.method === "GET" && req.pathname.endsWith("/leave")) {
      return jsonResponse([]);
    }
    if (req.method === "GET" && req.pathname.endsWith("/family-pharmacist-assessments")) {
      return jsonResponse([]);
    }
    requests.push(req);
    return handler(req);
  });
  return requests;
}

const sampleAccess: TenantAccountAccess = {
  user_id: "user-1",
  staff_id: "staff-1",
  login_id: "suzuki01",
  family_name: "鈴木",
  given_name: "花子",
  active: true,
  admin_tier: "store_user",
  is_corporation_admin: false,
  is_corporation_viewer: false,
  managed_store_ids: ["store-1"],
  managed_stores: [{ id: "store-1", name: "渋谷本店" }],
  job_title_id: "jt-1",
  job_title_name: "薬剤師",
  affiliated_stores: [
    { id: "store-1", name: "渋谷本店", editable: true, assignment_categories: ["regular"] },
    { id: "store-2", name: "新宿支店", editable: false, assignment_categories: ["support"] },
  ],
  permissions: [
    {
      id: "perm-1",
      target_scope: "store",
      store_id: "store-1",
      store_name: "渋谷本店",
      operation: "medication_history_confirm",
      conditions: {},
      valid_from: "2026-04-01",
      valid_to: null,
      granted_by: "admin-1",
      granted_at: "2026-04-01T00:00:00Z",
    },
    {
      id: "perm-2",
      target_scope: "store",
      store_id: "store-2",
      store_name: "新宿支店",
      operation: "medication_history_read",
      conditions: {},
      valid_from: "2026-04-01",
      valid_to: null,
      granted_by: "admin-1",
      granted_at: "2026-04-01T00:00:00Z",
    },
  ],
};

const sampleStores = [
  { id: "store-1", name: "渋谷本店", store_key: "shibuya" },
  { id: "store-2", name: "新宿支店", store_key: "shinjuku" },
];

describe("Issue #283: ユーザー詳細2ペイン画面骨格（TC-18〜TC-21）", () => {
  beforeEach(() => {
    navState.search = "";
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    navState.search = "";
  });

  it("TC-18: 検索導線（initialStoreId=null）では未選択状態で開き、左ペインの店舗クリックで右ペインが切り替わる", async () => {
    const user = userEvent.setup();
    render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email="suzuki@example.com"
        active={true}
        validUntil="2027-03-31"
        corporationRole="viewer"
        jobTitleName="薬剤師"
        initialStoreId={null}
        targetAccess={sampleAccess}
        availableStores={sampleStores}
      />,
    );

    expect(
      screen.getByText("左の一覧から店舗を選択すると、対象店舗の権限・役職を設定できます。"),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /新宿支店/ }));
    expect(screen.getByText("（store-2）")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "店舗管理者を付与" })).toBeInTheDocument();
  });

  it("TC-19: 店舗導線（initialStoreId 指定）では対象店舗が初期選択され、店舗権限の同期保存を実行できる", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.pathname === "/api/tenant/access/accounts/user-1/permissions/sync") {
        return jsonResponse(sampleAccess);
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email="suzuki@example.com"
        active={true}
        validUntil="2027-03-31"
        corporationRole="viewer"
        jobTitleName="薬剤師"
        initialStoreId="store-2"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        qualifications={[
          {
            id: "qual-1",
            kind: "pharmacist",
            identifier: "PH-12345",
            experience_years: "5",
            valid_from: "2020-04-01",
            valid_to: null,
            recorded_at: "2026-04-01T00:00:00Z",
            recorded_by: "admin-1",
          },
        ]}
      />,
    );

    expect(screen.getByText("（store-2）")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "店舗権限を同期保存" }));
    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests[0]?.body).toEqual({
      scope_store_id: "store-2",
      permissions: [
        {
          target_scope: "store",
          store_id: "store-2",
          operation: "medication_history_read",
          valid_from: "2026-04-01",
          valid_to: null,
        },
      ],
    });
    expect(await screen.findByText("新宿支店の店舗権限を同期保存しました。")).toBeInTheDocument();
  });

  it("TC-20: 資格未登録時は資格・免許タブへの誘導を表示し、管理薬剤師任命で店舗管理者同時付与と要件警告を表示する", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.method === "POST" && req.pathname === "/api/tenant/staff/staff-1/appointments") {
        return jsonResponse(
          {
            id: "appt-1",
            data: {
              store_id: "store-2",
              valid_from: "2026-05-01",
              valid_to: null,
              tenure_from: "2025-05-01",
              tenure_to: null,
              weekly_hours: "40",
              declaration: "unreported",
              grant_store_admin: true,
            },
            recorded_at: "2026-05-01T00:00:00Z",
            recorded_by: "admin-1",
            requirement_warnings: ["pharmacy_experience"],
            requirement_warning_messages: ["実務経験年数要件（3年以上）を満たしていません。"],
            store_admin_granted: true,
          },
          201,
        );
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    render(
      <QueryProvider>
        <UserDetailTwoPane
          mode="corporation_admin"
          userId="user-1"
          staffId="staff-1"
          fullName="鈴木 花子"
          loginId="suzuki01"
          email="suzuki@example.com"
          active={true}
          validUntil="2027-03-31"
          corporationRole={null}
          jobTitleName="薬剤師"
          initialStoreId="store-2"
          targetAccess={sampleAccess}
          availableStores={sampleStores}
          qualifications={[]}
        />
      </QueryProvider>,
    );

    const openQualButtons = screen.getAllByRole("button", { name: "資格・免許タブを開く" });
    expect(openQualButtons.length).toBeGreaterThanOrEqual(1);

    await user.click(screen.getByRole("button", { name: "管理薬剤師に任命" }));
    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests[0]?.body).toMatchObject({
      store_id: "store-2",
      grant_store_admin: true,
    });
    expect(
      await screen.findByText("要件警告: 実務経験年数要件（3年以上）を満たしていません。"),
    ).toBeInTheDocument();

    const [openQualButton] = openQualButtons;
    if (!openQualButton) throw new Error("資格を開くボタンがありません");
    await user.click(openQualButton);
    expect(screen.getByText("登録済みの資格・免許はありません。")).toBeInTheDocument();
  });

  it("TC-21: 店舗管理者は管理対象外店舗が閲覧のみとなり、法人専用APIを呼ばない", async () => {
    const user = userEvent.setup();
    navState.search = "from=store&storeId=store-1&storeName=%E6%B8%8B%E8%B0%B7%E6%9C%AC%E5%BA%97";

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({
          id: "store-admin-1",
          email: "sa@example.com",
          login_id: "sa01",
          display_name: "渋谷店舗管理者",
          affiliation_type: "tenant",
          tenant_id: "corp-1",
          roles: ["tenant_viewer"],
          status: "active",
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
        });
      }
      if (url.endsWith("/api/tenant/access/me")) {
        return Response.json({
          user_id: "store-admin-1",
          staff_id: "staff-sa-1",
          login_id: "sa01",
          family_name: "渋谷",
          given_name: "管理者",
          active: true,
          admin_tier: "store_admin",
          is_corporation_admin: false,
          is_corporation_viewer: false,
          managed_store_ids: ["store-1"],
          managed_stores: [{ id: "store-1", name: "渋谷本店" }],
          job_title_id: null,
          job_title_name: null,
          permissions: [],
        });
      }
      if (url.endsWith("/api/tenant/access/accounts/user-1")) {
        return Response.json(sampleAccess);
      }
      if (url.endsWith("/api/tenant/access/accounts/user-1/permissions/sync")) {
        return Response.json(sampleAccess);
      }
      throw new Error(`Unexpected fetch in store_admin mode: ${url}`);
    });

    render(
      <QueryProvider>
        <TenantUserDetailContainer userId="user-1" />
      </QueryProvider>,
    );

    expect(await screen.findByText("管理対象外（閲覧のみ）")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "店舗権限を同期保存" }));
    expect(await screen.findByText("渋谷本店の店舗権限を同期保存しました。")).toBeInTheDocument();

    // 管理対象外店舗（store-2）へ切り替えると編集不可・保存ボタン非表示
    await user.click(screen.getByRole("button", { name: /新宿支店/ }));
    expect(
      screen.getByText("この店舗は管理対象外のため閲覧のみです。権限や役職の変更はできません。"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "店舗権限を同期保存" })).not.toBeInTheDocument();

    const calledUrls = fetchSpy.mock.calls.map(([input]) =>
      typeof input === "string" ? input : input instanceof URL ? input.href : input.url,
    );
    expect(calledUrls.some((u) => u.includes("/qualifications"))).toBe(false);
    expect(calledUrls.some((u) => u.includes("/appointments"))).toBe(false);
    expect(calledUrls.some((u) => u.includes("/audit-logs"))).toBe(false);
  });

  it("法人管理者モードでは資格・任命・所属一覧を業務基準日 as_of 付きで取得する", async () => {
    navState.search = "from=users";
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({
          id: "corp-admin-1",
          email: "ca@example.com",
          login_id: "ca01",
          display_name: "法人管理者",
          affiliation_type: "tenant",
          tenant_id: "corp-1",
          roles: ["tenant_admin"],
          status: "active",
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
        });
      }
      if (url.endsWith("/api/tenant/access/me")) {
        return Response.json({
          user_id: "corp-admin-1",
          staff_id: "staff-ca-1",
          login_id: "ca01",
          family_name: "法人",
          given_name: "管理者",
          active: true,
          admin_tier: "corporation_admin",
          is_corporation_admin: true,
          is_corporation_viewer: false,
          managed_store_ids: [],
          managed_stores: [],
          job_title_id: null,
          job_title_name: null,
          permissions: [],
        });
      }
      if (url.endsWith("/api/tenant/access/accounts/user-1")) {
        return Response.json(sampleAccess);
      }
      if (url.endsWith("/api/tenant/staff/appointment-stores")) {
        return Response.json(sampleStores);
      }
      if (
        url.includes("/qualifications") ||
        url.includes("/appointments") ||
        url.includes("/relations")
      ) {
        return Response.json([]);
      }
      if (url.endsWith("/api/tenant/statutory-posts/security-officer")) {
        return Response.json(null);
      }
      if (url.endsWith("/api/tenant/access/audit-logs")) {
        return Response.json([]);
      }
      throw new Error(`Unexpected fetch in corporation_admin mode: ${url}`);
    });

    render(
      <QueryProvider>
        <TenantUserDetailContainer userId="user-1" />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { name: "鈴木 花子", level: 2 })).toBeInTheDocument();

    await waitFor(() => {
      const calledUrls = fetchSpy.mock.calls.map(([input]) =>
        typeof input === "string" ? input : input instanceof URL ? input.href : input.url,
      );
      const qualUrl = calledUrls.find((u) => u.includes("/qualifications"));
      const apptUrl = calledUrls.find(
        (u) => u.includes("/appointments") && !u.includes("/appointments/history"),
      );
      const relUrl = calledUrls.find(
        (u) => u.includes("/relations") && !u.includes("/relations/history"),
      );

      expect(qualUrl).toMatch(/as_of=\d{4}-\d{2}-\d{2}/);
      expect(apptUrl).toMatch(/as_of=\d{4}-\d{2}-\d{2}/);
      expect(relUrl).toMatch(/as_of=\d{4}-\d{2}-\d{2}/);
    });
  });

  it("店舗権限ごとに異なる有効期間を保持し、未編集権限の有効期間を上書きせずに変更分のみ更新する", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.pathname === "/api/tenant/access/accounts/user-1/permissions/sync") {
        return jsonResponse(sampleAccess);
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    const multiDateAccess: TenantAccountAccess = {
      ...sampleAccess,
      permissions: [
        {
          id: "perm-read",
          target_scope: "store",
          store_id: "store-2",
          store_name: "新宿支店",
          operation: "medication_history_read",
          conditions: {},
          valid_from: "2026-04-01",
          valid_to: null,
          granted_by: "admin-1",
          granted_at: "2026-04-01T00:00:00Z",
        },
        {
          id: "perm-write",
          target_scope: "store",
          store_id: "store-2",
          store_name: "新宿支店",
          operation: "medication_history_write",
          conditions: {},
          valid_from: "2026-04-10",
          valid_to: "2026-04-30",
          granted_by: "admin-1",
          granted_at: "2026-04-10T00:00:00Z",
        },
      ],
    };

    render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email="suzuki@example.com"
        active={true}
        validUntil="2027-03-31"
        corporationRole="admin"
        jobTitleName="薬剤師"
        initialStoreId="store-2"
        targetAccess={multiDateAccess}
        availableStores={sampleStores}
      />,
    );

    // 1. 日付未編集で保存しても各権限の元の有効期間がそのまま保持される
    await user.click(screen.getByRole("button", { name: "店舗権限を同期保存" }));
    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests.at(-1)?.body).toEqual({
      scope_store_id: "store-2",
      permissions: [
        {
          target_scope: "store",
          store_id: "store-2",
          operation: "medication_history_read",
          valid_from: "2026-04-01",
          valid_to: null,
        },
        {
          target_scope: "store",
          store_id: "store-2",
          operation: "medication_history_write",
          valid_from: "2026-04-10",
          valid_to: "2026-04-30",
        },
      ],
    });

    // 2. 薬歴記載の終了日だけ変更して保存すると、薬歴閲覧の期間は保持されたまま薬歴記載のみ更新される
    const writeEndInput = screen.getByLabelText("薬歴記載 終了日（任意）");
    await user.clear(writeEndInput);
    await user.type(writeEndInput, "2026-05-15");
    await user.click(screen.getByRole("button", { name: "店舗権限を同期保存" }));

    await waitFor(() => expect(requests).toHaveLength(2));
    expect(requests.at(-1)?.body).toEqual({
      scope_store_id: "store-2",
      permissions: [
        {
          target_scope: "store",
          store_id: "store-2",
          operation: "medication_history_read",
          valid_from: "2026-04-01",
          valid_to: null,
        },
        {
          target_scope: "store",
          store_id: "store-2",
          operation: "medication_history_write",
          valid_from: "2026-04-10",
          valid_to: "2026-05-15",
        },
      ],
    });
  });

  it("Issue #307: ベンダーモードで資格・免許の登録、職種変更、情報セキュリティ責任者の任命・解除を実行できる", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.pathname === "/api/vendor/corporations/corp-a/staff/staff-1/qualifications") {
        return jsonResponse(
          {
            id: "qual-1",
            kind: "pharmacist",
            identifier: "PH-999",
            experience_years: "5",
            valid_from: "2026-04-01",
            valid_to: null,
            recorded_at: "2026-04-01T00:00:00Z",
            recorded_by: "vendor-1",
          },
          201,
        );
      }
      if (req.pathname === "/api/vendor/corporations/corp-a/access/accounts/user-1/job-title") {
        return jsonResponse({
          ...sampleAccess,
          job_title_id: "jt-2",
          job_title_name: "事務",
        });
      }
      if (req.pathname === "/api/vendor/corporations/corp-a/statutory-posts/security_officer") {
        return jsonResponse(
          {
            id: "so-1",
            post_type: "security_officer",
            scope_type: "corporation",
            store_id: null,
            staff_id: "staff-1",
            user_id: "user-1",
            family_name: "鈴木",
            given_name: "花子",
            valid_from: "2026-04-01",
            valid_to: null,
            appointed_by: "vendor-1",
            appointed_at: "2026-04-01T00:00:00Z",
            ended_by: null,
            ended_at: null,
            active: true,
          },
          201,
        );
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    render(
      <QueryProvider>
        <UserDetailTwoPane
          mode="vendor"
          corporationId="corp-a"
          userId="user-1"
          staffId="staff-1"
          fullName="鈴木 花子"
          loginId="suzuki01"
          email="suzuki@example.com"
          active={true}
          validUntil="2027-03-31"
          corporationRole={null}
          jobTitleName="薬剤師"
          jobTitles={[
            {
              id: "jt-1",
              name: "薬剤師",
              system_key: "pharmacist",
              default_operations: ["medication_history_read"],
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
            },
            {
              id: "jt-2",
              name: "事務",
              system_key: "clerk",
              default_operations: ["medication_history_read"],
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
            },
          ]}
          initialStoreId={null}
          targetAccess={sampleAccess}
          availableStores={sampleStores}
          securityOfficer={null}
        />
      </QueryProvider>,
    );

    // 1. 基本情報・法人権限タブで職種変更・情報セキュリティ責任者任命
    await user.click(screen.getByRole("tab", { name: "基本情報・法人権限" }));
    await user.click(screen.getByRole("button", { name: "職種を更新" }));
    await waitFor(() =>
      expect(
        requests.find(
          (req) =>
            req.pathname === "/api/vendor/corporations/corp-a/access/accounts/user-1/job-title",
        )?.body,
      ).toEqual({ job_title_id: "jt-1" }),
    );

    await user.click(screen.getByRole("button", { name: "情報セキュリティ責任者に任命" }));
    await waitFor(() =>
      expect(
        requests.find(
          (req) =>
            req.pathname === "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
        )?.body,
      ).toEqual({ staff_id: "staff-1" }),
    );

    // 2. 資格・免許タブで資格登録
    await user.click(screen.getByRole("tab", { name: "資格・免許" }));
    await user.type(screen.getByLabelText(/登録番号/), "PH-999");
    await user.click(screen.getByRole("button", { name: "資格・免許を登録" }));
    await waitFor(() =>
      expect(
        requests.find(
          (req) => req.pathname === "/api/vendor/corporations/corp-a/staff/staff-1/qualifications",
        )?.body,
      ).toMatchObject({
        kind: "薬剤師",
        identifier: "PH-999",
      }),
    );
  });

  it("AC-01-1 / AC-01-2 / AC-01-3: 通常配属ラベル・資格ガード分離・当該店舗在籍開始日入力が正しく動作する", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.method === "POST" && req.pathname === "/api/tenant/staff/staff-1/appointments") {
        return jsonResponse(
          {
            id: "appt-1",
            data: {
              store_id: "store-1",
              valid_from: "2026-12-06",
              valid_to: null,
              tenure_from: "2025-01-01",
              tenure_to: null,
              weekly_hours: "40",
              declaration: "unreported",
              grant_store_admin: true,
            },
            recorded_at: "2026-12-06T00:00:00Z",
            recorded_by: "admin-1",
            requirement_warnings: [],
            requirement_warning_messages: [],
            store_admin_granted: true,
          },
          201,
        );
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    const pharmacistOnlyView = render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="山田 花子"
        loginId="yamada"
        email="yamada@example.com"
        active={true}
        validUntil="2027-03-31"
        corporationRole={null}
        jobTitleName="薬剤師"
        jobTitles={[]}
        initialStoreId="store-1"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        qualifications={[
          {
            id: "q-1",
            kind: "薬剤師",
            identifier: "PH-001",
            experience_years: "3",
            valid_from: "2020-01-01",
            valid_to: null,
            recorded_at: "2026-01-01T00:00:00Z",
            recorded_by: "admin-1",
          },
        ]}
        relations={[
          {
            id: "rel-1",
            store_id: "store-1",
            category: "regular",
            valid_from: "2020-01-01",
            valid_to: null,
            recorded_at: "2026-01-01T00:00:00Z",
            recorded_by: "admin-1",
          },
        ]}
        securityOfficer={null}
      />,
    );

    // AC-01-1: regular 配属が「通常配属」と表示され、「主所属」「常勤」は表示されない
    expect(screen.getAllByText("通常配属").length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText(/主所属/)).not.toBeInTheDocument();
    expect(screen.queryByText(/常勤/)).not.toBeInTheDocument();
    expect(screen.getByText(/yamada@example\.com/)).toBeVisible();
    expect(screen.getByText(/2027-03-31/)).toBeVisible();

    // AC-01-2: 薬剤師のみ保有時は管理薬剤師ガード通過、薬歴確定(保険薬剤師)案内は表示
    expect(document.body.textContent).not.toContain("管理薬剤師の任命には薬剤師資格が必要です");
    expect(document.body.textContent).toContain("有効な保険薬剤師の資格登録が必要です");
    expect(screen.getByText("薬剤師資格あり")).toBeVisible();

    // AC-01-3: 当該店舗在籍開始日を入力して送信すると tenure_from に反映される
    const tenureInput = screen.getByLabelText(/当該店舗在籍開始日/);
    await user.clear(tenureInput);
    await user.type(tenureInput, "2025-01-01");
    await user.click(screen.getByRole("button", { name: "管理薬剤師に任命" }));
    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests[0]?.body).toMatchObject({
      store_id: "store-1",
      tenure_from: "2025-01-01",
    });
    pharmacistOnlyView.unmount();

    // AC-01-2 (逆パターン): 保険薬剤師のみ保有時は薬歴確定案内なし・管理薬剤師案内あり
    render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="山田 花子"
        loginId="yamada"
        email={null}
        active={true}
        validUntil={null}
        corporationRole={null}
        jobTitleName="薬剤師"
        jobTitles={[]}
        initialStoreId="store-1"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        qualifications={[
          {
            id: "q-2",
            kind: "保険薬剤師",
            identifier: "IP-001",
            experience_years: "3",
            valid_from: "2020-01-01",
            valid_to: null,
            recorded_at: "2026-01-01T00:00:00Z",
            recorded_by: "admin-1",
          },
        ]}
        securityOfficer={null}
      />,
    );

    expect(document.body.textContent).toContain("管理薬剤師の任命には薬剤師資格が必要です");
    expect(document.body.textContent).not.toContain("有効な保険薬剤師の資格登録が必要です");
    expect(screen.getByText("保険薬剤師資格あり")).toBeVisible();
  });

  it("パスワード再設定フォームで自動生成ボタンから安全なパスワードを設定して再設定できる", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.method === "POST" && req.pathname === "/api/tenant/staff/staff-1/reset-password") {
        return jsonResponse({
          id: "staff-1",
          user_id: "user-1",
          family_name: "山田",
          given_name: "花子",
          contact: null,
          active: true,
          valid_until: null,
        });
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="山田 花子"
        loginId="yamada"
        email={null}
        active={true}
        validUntil={null}
        corporationRole={null}
        jobTitleName="薬剤師"
        jobTitles={[]}
        initialStoreId="store-1"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        qualifications={[]}
        securityOfficer={null}
      />,
    );

    await user.click(screen.getByRole("button", { name: "パスワード再設定" }));
    await user.click(screen.getByRole("button", { name: "安全なパスワードを自動生成" }));

    const input = screen.getByLabelText(/新しいパスワード/, {
      selector: "input",
    }) as HTMLInputElement;
    expect(input.value.length).toBeGreaterThanOrEqual(13);
    const expected = input.value;

    await user.click(screen.getByRole("button", { name: "再設定を実行" }));
    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests[0]?.body).toEqual({ password: expected });
  });

  it("Issue #361 TC-01: 管理栄養士およびその他（自由入力）の資格種別を登録できる", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.method === "POST" && req.pathname === "/api/tenant/staff/staff-1/qualifications") {
        return jsonResponse(
          {
            id: "qual-new",
            kind: String(req.body?.kind ?? "管理栄養士"),
            identifier: String(req.body?.identifier ?? "RD-1001"),
            experience_years: "2",
            valid_from: "2026-04-01",
            valid_to: null,
            recorded_at: "2026-04-01T09:00:00+09:00",
            recorded_by: "admin-1",
          },
          201,
        );
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    render(
      <QueryProvider>
        <UserDetailTwoPane
          mode="corporation_admin"
          userId="user-1"
          staffId="staff-1"
          fullName="鈴木 花子"
          loginId="suzuki01"
          email={null}
          active={true}
          validUntil={null}
          corporationRole="admin"
          jobTitleName="管理栄養士"
          initialStoreId={null}
          targetAccess={sampleAccess}
          availableStores={sampleStores}
          qualifications={[]}
          securityOfficer={null}
        />
      </QueryProvider>,
    );

    await user.click(screen.getByRole("tab", { name: "資格・免許" }));
    await user.click(screen.getByRole("combobox", { name: "資格種別" }));
    await user.click(screen.getByRole("option", { name: "管理栄養士" }));
    await user.type(screen.getByLabelText(/登録番号/), "RD-1001");
    await user.click(screen.getByRole("button", { name: "資格・免許を登録" }));

    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests[0]?.body).toMatchObject({ kind: "管理栄養士", identifier: "RD-1001" });

    await user.click(screen.getByRole("combobox", { name: "資格種別" }));
    await user.click(screen.getByRole("option", { name: "その他（自由入力）" }));
    await user.type(screen.getByLabelText(/資格名（自由入力）/), "認定薬剤師");
    await user.type(screen.getByLabelText(/登録番号/), "CERT-2002");
    await user.click(screen.getByRole("button", { name: "資格・免許を登録" }));

    await waitFor(() => expect(requests).toHaveLength(2));
    expect(requests[1]?.body).toMatchObject({ kind: "認定薬剤師", identifier: "CERT-2002" });
  }, 15_000);

  it("Issue #361 TC-02: 法人・ベンダーから資格訂正ができ、corporation_viewer は閲覧専用となる", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.pathname === "/api/tenant/staff/staff-1/qualifications/qual-1") {
        return jsonResponse({
          id: "qual-1",
          kind: "認定薬剤師",
          identifier: "CERT-9999",
          experience_years: "5",
          valid_from: "2026-04-01",
          valid_to: null,
          recorded_at: "2026-04-02T09:00:00+09:00",
          recorded_by: "admin-1",
        });
      }
      if (req.pathname === "/api/vendor/corporations/corp-1/staff/staff-1/qualifications/qual-1") {
        return jsonResponse({
          id: "qual-1",
          kind: "薬剤師",
          identifier: "PH-8888",
          experience_years: "6",
          valid_from: "2026-04-01",
          valid_to: null,
          recorded_at: "2026-04-02T09:00:00+09:00",
          recorded_by: "vendor-1",
        });
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    const existingQuals: Qualification[] = [
      {
        id: "qual-1",
        kind: "認定薬剤師",
        identifier: "CERT-1111",
        experience_years: "4",
        valid_from: "2026-04-01",
        valid_to: null,
        recorded_at: "2026-04-01T09:00:00+09:00",
        recorded_by: "admin-1",
      },
    ];

    const { rerender } = render(
      <QueryProvider>
        <UserDetailTwoPane
          mode="corporation_admin"
          userId="user-1"
          staffId="staff-1"
          fullName="鈴木 花子"
          loginId="suzuki01"
          email={null}
          active={true}
          validUntil={null}
          corporationRole="admin"
          jobTitleName="薬剤師"
          initialStoreId={null}
          targetAccess={sampleAccess}
          availableStores={sampleStores}
          qualifications={existingQuals}
          securityOfficer={null}
        />
      </QueryProvider>,
    );

    await user.click(screen.getByRole("tab", { name: "資格・免許" }));
    await user.click(screen.getByRole("button", { name: "訂正" }));
    const idInput = screen.getByLabelText(/訂正後の登録番号/, { selector: "input" });
    await user.clear(idInput);
    await user.type(idInput, "CERT-9999");
    await user.click(screen.getByRole("button", { name: "訂正を保存" }));

    await waitFor(() =>
      expect(
        requests.find((req) => req.pathname === "/api/tenant/staff/staff-1/qualifications/qual-1")
          ?.body,
      ).toMatchObject({ kind: "認定薬剤師", identifier: "CERT-9999" }),
    );

    rerender(
      <QueryProvider>
        <UserDetailTwoPane
          mode="vendor"
          corporationId="corp-1"
          userId="user-1"
          staffId="staff-1"
          fullName="鈴木 花子"
          loginId="suzuki01"
          email={null}
          active={true}
          validUntil={null}
          corporationRole="admin"
          jobTitleName="薬剤師"
          initialStoreId={null}
          targetAccess={sampleAccess}
          availableStores={sampleStores}
          qualifications={existingQuals}
          securityOfficer={null}
        />
      </QueryProvider>,
    );

    await user.click(screen.getByRole("button", { name: "訂正" }));
    await user.click(screen.getByRole("combobox", { name: "訂正後の資格種別" }));
    await user.click(screen.getByRole("option", { name: "薬剤師" }));
    await user.click(screen.getByRole("button", { name: "訂正を保存" }));

    await waitFor(() =>
      expect(
        requests.find(
          (req) =>
            req.pathname === "/api/vendor/corporations/corp-1/staff/staff-1/qualifications/qual-1",
        )?.body,
      ).toMatchObject({ kind: "薬剤師" }),
    );

    rerender(
      <QueryProvider>
        <UserDetailTwoPane
          mode="corporation_viewer"
          userId="user-1"
          staffId="staff-1"
          fullName="鈴木 花子"
          loginId="suzuki01"
          email={null}
          active={true}
          validUntil={null}
          corporationRole="viewer"
          jobTitleName="薬剤師"
          initialStoreId={null}
          targetAccess={sampleAccess}
          availableStores={sampleStores}
          qualifications={existingQuals}
          securityOfficer={null}
        />
      </QueryProvider>,
    );

    expect(screen.queryByRole("button", { name: "資格・免許を登録" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "訂正" })).not.toBeInTheDocument();
  });

  it("Issue #361 TC-03: 履歴タブの監査用記録時点照会で recorded_as_of 付き資格スナップショットを取得できる", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.method === "GET" && req.pathname === "/api/tenant/staff/staff-1/qualifications") {
        const matched =
          req.searchParams.get("as_of") === "2026-03-01" &&
          req.searchParams.get("recorded_as_of") === "2026-03-01T12:30:00+09:00";
        return jsonResponse(
          matched
            ? [
                {
                  id: "qual-snap",
                  kind: "栄養士",
                  identifier: "NU-777",
                  experience_years: "1",
                  valid_from: "2026-01-01",
                  valid_to: null,
                  recorded_at: "2026-02-01T10:00:00+09:00",
                  recorded_by: "admin-1",
                },
              ]
            : [],
        );
      }
      if (req.method === "GET" && req.pathname === "/api/tenant/staff/staff-1/relations") {
        return jsonResponse([]);
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    render(
      <UserDetailTwoPane
        mode="corporation_viewer"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole="viewer"
        jobTitleName="栄養士"
        initialStoreId={null}
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        qualifications={[]}
        securityOfficer={null}
      />,
    );

    await user.click(screen.getByRole("tab", { name: "履歴" }));
    const asOfInput = screen.getByLabelText(/有効基準日/, { selector: "input" });
    await user.clear(asOfInput);
    await user.type(asOfInput, "2026-03-01");
    await user.type(
      screen.getByLabelText(/記録時点（任意）/, { selector: "input" }),
      "2026-03-01T12:30",
    );
    await user.click(screen.getByRole("button", { name: "指定時点で照会" }));

    expect(await screen.findByText("NU-777")).toBeVisible();
    expect(
      requests.some((req) => req.pathname === "/api/tenant/staff/staff-1/qualifications"),
    ).toBe(true);
  });

  it("Issue #362 TC-01: 雇用区分が上部サマリに表示され、雇用契約（自由入力含む）の登録・訂正・終了・切替を実行できる", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.method === "POST" && req.pathname === "/api/tenant/staff/staff-1/relations") {
        return jsonResponse(
          {
            id: "rel-contract-1",
            category: "時短正社員",
            store_id: null,
            valid_from: "2026-04-01",
            valid_to: null,
            recorded_at: "2026-04-01T09:00:00+09:00",
            recorded_by: "admin-1",
          },
          201,
        );
      }
      if (req.pathname === "/api/tenant/staff/staff-1/relations/rel-contract-1") {
        return jsonResponse({
          id: "rel-contract-1",
          category: "パート・アルバイト",
          store_id: null,
          valid_from: "2026-04-01",
          valid_to: null,
          recorded_at: "2026-04-02T09:00:00+09:00",
          recorded_by: "admin-1",
        });
      }
      if (req.pathname === "/api/tenant/staff/staff-1/relations/rel-contract-1/end") {
        return jsonResponse({
          id: "rel-contract-1",
          category: "パート・アルバイト",
          store_id: null,
          valid_from: "2026-04-01",
          valid_to: "2026-06-30",
          recorded_at: "2026-04-03T09:00:00+09:00",
          recorded_by: "admin-1",
        });
      }
      if (req.pathname === "/api/tenant/staff/staff-1/relations/rel-contract-1/change") {
        return jsonResponse(
          {
            id: "rel-contract-2",
            category: "正社員",
            store_id: null,
            valid_from: "2026-07-01",
            valid_to: null,
            recorded_at: "2026-04-04T09:00:00+09:00",
            recorded_by: "admin-1",
          },
          201,
        );
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    const { rerender } = render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole="admin"
        jobTitleName="薬剤師"
        initialStoreId={null}
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        relations={[]}
        securityOfficer={null}
      />,
    );

    expect(screen.getByText("雇用区分: 未登録")).toBeVisible();

    await user.click(screen.getByRole("tab", { name: "基本情報・法人権限" }));
    await user.click(screen.getByRole("combobox", { name: "雇用区分" }));
    await user.click(screen.getByRole("option", { name: "その他（自由入力）" }));
    await user.type(screen.getByLabelText(/雇用区分（自由入力）/), "時短正社員");
    await user.click(screen.getByRole("button", { name: "雇用契約を登録" }));

    await waitFor(() =>
      expect(
        requests.find(
          (req) => req.method === "POST" && req.pathname === "/api/tenant/staff/staff-1/relations",
        )?.body,
      ).toMatchObject({ kind: "contract", category: "時短正社員" }),
    );

    rerender(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole="admin"
        jobTitleName="薬剤師"
        initialStoreId={null}
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        relations={[
          {
            id: "rel-contract-1",
            category: "時短正社員",
            store_id: null,
            valid_from: "2026-04-01",
            valid_to: null,
            recorded_at: "2026-04-01T09:00:00+09:00",
            recorded_by: "admin-1",
          },
        ]}
        securityOfficer={null}
      />,
    );

    expect(screen.getByText("雇用区分: 時短正社員")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "契約を訂正" }));
    await user.click(screen.getByRole("combobox", { name: "変更後の雇用区分" }));
    await user.click(screen.getByRole("option", { name: "パート・アルバイト" }));
    await user.click(screen.getByRole("button", { name: "契約訂正を保存" }));
    await waitFor(() =>
      expect(
        requests.find(
          (req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-contract-1",
        )?.body,
      ).toMatchObject({ kind: "contract", category: "パート・アルバイト" }),
    );

    await user.click(screen.getByRole("button", { name: "契約を終了" }));
    const endDateInput = screen.getByLabelText(/契約終了確定日/, { selector: "input" });
    await user.clear(endDateInput);
    await user.type(endDateInput, "2026-06-30");
    await user.click(screen.getByRole("button", { name: "契約終了を確定" }));
    await waitFor(() =>
      expect(
        requests.find(
          (req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-contract-1/end",
        )?.body,
      ).toEqual({ end_date: "2026-06-30" }),
    );

    await user.click(screen.getByRole("button", { name: "契約を切替" }));
    await user.click(screen.getByRole("combobox", { name: "変更後の雇用区分" }));
    await user.click(screen.getByRole("option", { name: "正社員" }));
    await user.click(screen.getByRole("button", { name: "契約切替を保存" }));
    await waitFor(() =>
      expect(
        requests.find(
          (req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-contract-1/change",
        )?.body,
      ).toMatchObject({ kind: "contract", category: "正社員" }),
    );
  });

  it("Issue #362 TC-02: 店舗配属の訂正・終了・異動切替を実行でき、corporation_viewer は変更操作不可となる", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (req.pathname === "/api/tenant/staff/staff-1/relations/rel-assign-1") {
        return jsonResponse({
          id: "rel-assign-1",
          category: "support",
          store_id: "store-1",
          valid_from: "2026-04-01",
          valid_to: null,
          recorded_at: "2026-04-02T09:00:00+09:00",
          recorded_by: "admin-1",
        });
      }
      if (req.pathname === "/api/tenant/staff/staff-1/relations/rel-assign-1/end") {
        return jsonResponse({
          id: "rel-assign-1",
          category: "regular",
          store_id: "store-1",
          valid_from: "2026-04-01",
          valid_to: "2026-05-31",
          recorded_at: "2026-04-03T09:00:00+09:00",
          recorded_by: "admin-1",
        });
      }
      if (req.pathname === "/api/tenant/staff/staff-1/relations/rel-assign-1/change") {
        return jsonResponse(
          {
            id: "rel-assign-2",
            category: "regular",
            store_id: "store-2",
            valid_from: "2026-06-01",
            valid_to: null,
            recorded_at: "2026-04-04T09:00:00+09:00",
            recorded_by: "admin-1",
          },
          201,
        );
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    const sampleRelations: StaffRelation[] = [
      {
        id: "rel-assign-1",
        category: "regular",
        store_id: "store-1",
        valid_from: "2026-04-01",
        valid_to: null,
        recorded_at: "2026-04-01T09:00:00+09:00",
        recorded_by: "admin-1",
      },
    ];
    const sampleAssignmentHistory = [
      {
        id: "rel-assign-1",
        category: "regular",
        store_id: "store-1",
        store_name: "渋谷本店",
        valid_from: "2026-04-01",
        valid_to: null,
        effective_valid_to: null,
        cancelled: false,
        revision_count: 1,
        recorded_at: "2026-04-01T09:00:00+09:00",
        recorded_by: "admin-1",
      },
    ];

    const { rerender } = render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole="admin"
        jobTitleName="薬剤師"
        initialStoreId="store-1"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        relations={sampleRelations}
        assignmentHistory={sampleAssignmentHistory}
        securityOfficer={null}
      />,
    );

    // 配属操作は「所属・店舗設定」から配属履歴タブへ移行した（#416）
    await user.click(screen.getByRole("button", { name: "配属履歴タブを開く" }));
    await user.click(screen.getByRole("button", { name: "配属を訂正" }));
    await user.click(screen.getByRole("combobox", { name: "変更後の配属区分" }));
    await user.click(screen.getByRole("option", { name: "応援" }));
    await user.click(screen.getByRole("button", { name: "配属訂正を保存" }));
    await waitFor(() =>
      expect(
        requests.find((req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-assign-1")
          ?.body,
      ).toMatchObject({ kind: "assignment", store_id: "store-1", category: "support" }),
    );

    await user.click(screen.getByRole("button", { name: "配属を終了" }));
    const assignEndInput = screen.getByLabelText(/配属の最終在籍日/, { selector: "input" });
    await user.clear(assignEndInput);
    await user.type(assignEndInput, "2026-05-31");
    await user.click(screen.getByRole("button", { name: "配属終了を確定" }));
    await waitFor(() =>
      expect(
        requests.find(
          (req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-assign-1/end",
        )?.body,
      ).toEqual({ end_date: "2026-06-01" }),
    );

    await user.click(screen.getByRole("button", { name: "異動・切替" }));
    await user.click(screen.getByRole("combobox", { name: "異動先店舗" }));
    await user.click(screen.getByRole("option", { name: /新宿支店/ }));
    await user.click(screen.getByRole("button", { name: "異動・切替を保存" }));
    await waitFor(() =>
      expect(
        requests.find(
          (req) => req.pathname === "/api/tenant/staff/staff-1/relations/rel-assign-1/change",
        )?.body,
      ).toMatchObject({ kind: "assignment", store_id: "store-2" }),
    );

    rerender(
      <UserDetailTwoPane
        mode="corporation_viewer"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole="viewer"
        jobTitleName="薬剤師"
        initialStoreId="store-1"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        relations={sampleRelations}
        assignmentHistory={sampleAssignmentHistory}
        securityOfficer={null}
      />,
    );

    expect(
      screen.getByText(/店舗配属の登録・異動だけでは店舗アクセスや業務操作権限は付与されません/),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "配属を訂正" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "配属を終了" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "異動・切替" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "配属を取り消す" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "配属を登録" })).not.toBeInTheDocument();

    cleanup();
    render(
      <UserDetailTwoPane
        mode="store_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole={null}
        jobTitleName="薬剤師"
        initialStoreId="store-1"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        managedStoreIds={["store-1"]}
        relations={sampleRelations}
        securityOfficer={null}
      />,
    );

    expect(screen.queryByRole("tab", { name: "配属履歴" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "配属を訂正" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "配属を終了" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "異動・切替" })).not.toBeInTheDocument();
  });

  it("Issue #362 TC-03: 履歴タブの記録時点照会で recorded_as_of 付き所属・配属スナップショットを取得できる", async () => {
    const user = userEvent.setup();
    stubFetch((req) => {
      if (req.method === "GET" && req.pathname === "/api/tenant/staff/staff-1/qualifications") {
        return jsonResponse([]);
      }
      if (req.method === "GET" && req.pathname === "/api/tenant/staff/staff-1/relations") {
        const matched =
          req.searchParams.get("as_of") === "2026-03-01" &&
          req.searchParams.get("recorded_as_of") === "2026-03-01T15:00:00+09:00";
        return jsonResponse(
          matched
            ? [
                {
                  id: "rel-snap-1",
                  category: "正社員",
                  store_id: null,
                  valid_from: "2026-01-01",
                  valid_to: null,
                  recorded_at: "2026-02-01T10:00:00+09:00",
                  recorded_by: "admin-1",
                },
                {
                  id: "rel-snap-2",
                  category: "regular",
                  store_id: "store-1",
                  valid_from: "2026-01-01",
                  valid_to: null,
                  recorded_at: "2026-02-01T10:00:00+09:00",
                  recorded_by: "admin-1",
                },
              ]
            : [],
        );
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    render(
      <UserDetailTwoPane
        mode="corporation_viewer"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole="viewer"
        jobTitleName="薬剤師"
        initialStoreId={null}
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        relations={[]}
        securityOfficer={null}
      />,
    );

    await user.click(screen.getByRole("tab", { name: "履歴" }));
    const asOfInput = screen.getByLabelText(/有効基準日/, { selector: "input" });
    await user.clear(asOfInput);
    await user.type(asOfInput, "2026-03-01");
    await user.type(
      screen.getByLabelText(/記録時点（任意）/, { selector: "input" }),
      "2026-03-01T15:00",
    );
    await user.click(screen.getByRole("button", { name: "指定時点で照会" }));

    expect(await screen.findByText("雇用契約")).toBeVisible();
    expect(screen.getByText("店舗配属")).toBeVisible();
    expect(screen.getByText("渋谷本店")).toBeVisible();
  });

  it("Issue #363 TC-01: 管理薬剤師要件評価（/assessment）で要件不足理由と充足状態を表示できる", async () => {
    const user = userEvent.setup();
    let assessCount = 0;
    stubFetch((req) => {
      if (
        req.method === "GET" &&
        req.pathname === "/api/tenant/staff/staff-1/appointments/assessment"
      ) {
        assessCount += 1;
        if (assessCount === 1) {
          return jsonResponse({
            as_of: "2026-04-01",
            store_id: "store-1",
            status: "non_compliant",
            missing: ["pharmacy_experience", "weekly_hours"],
          });
        }
        return jsonResponse({
          as_of: "2026-04-01",
          store_id: "store-1",
          status: "compliant",
          missing: [],
        });
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });

    render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole="admin"
        jobTitleName="薬剤師"
        initialStoreId="store-1"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        appointments={[
          {
            id: "appt-1",
            recorded_at: "2026-04-01T09:00:00+09:00",
            recorded_by: "admin-1",
            data: {
              store_id: "store-1",
              valid_from: "2026-04-01",
              valid_to: null,
              tenure_from: "2026-04-01",
              tenure_to: null,
              weekly_hours: "20",
              declaration: "declared",
            },
          },
        ]}
        securityOfficer={null}
      />,
    );

    expect(await screen.findByText("管理薬剤師の要件不足があります")).toBeVisible();
    expect(screen.getByText("保険薬局での勤務経験年数が要件を満たしていません")).toBeVisible();
    expect(screen.getByText("週所定労働時間が要件を満たしていません")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "要件を評価" }));
    expect(await screen.findByText("管理薬剤師の施設基準要件を充足しています。")).toBeVisible();
  });

  it("Issue #363 TC-02: 管理薬剤師の訂正・終了・他法人兼務申告確認ができ、corporation_viewer は閲覧専用となる", async () => {
    const user = userEvent.setup();
    const requests = stubFetch((req) => {
      if (
        req.method === "GET" &&
        req.pathname === "/api/tenant/staff/staff-1/appointments/assessment"
      ) {
        return jsonResponse({
          as_of: "2026-04-01",
          store_id: "store-1",
          status: "compliant",
          missing: [],
        });
      }
      if (req.pathname === "/api/tenant/staff/staff-1/appointments/appt-1") {
        return jsonResponse({
          id: "appt-1",
          recorded_at: "2026-04-02T09:00:00+09:00",
          recorded_by: "admin-1",
          data: {
            store_id: "store-1",
            valid_from: "2026-04-01",
            valid_to: "2026-06-30",
            tenure_from: "2026-04-01",
            tenure_to: null,
            weekly_hours: "40",
            declaration: "confirmed",
          },
        });
      }
      throw new Error(`想定外の通信: ${req.method} ${req.pathname}`);
    });
    const onMutated = vi.fn();

    const sampleAppointments: StaffAppointment[] = [
      {
        id: "appt-1",
        recorded_at: "2026-04-01T09:00:00+09:00",
        recorded_by: "admin-1",
        data: {
          store_id: "store-1",
          valid_from: "2026-04-01",
          valid_to: null,
          tenure_from: "2026-04-01",
          tenure_to: "2026-12-31",
          weekly_hours: "40",
          declaration: "declared",
        },
      },
    ];

    const { rerender } = render(
      <UserDetailTwoPane
        mode="corporation_admin"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole="admin"
        jobTitleName="薬剤師"
        initialStoreId="store-1"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        appointments={sampleAppointments}
        securityOfficer={null}
        onMutated={onMutated}
      />,
    );

    expect(await screen.findByText("他法人兼務申告あり")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "訂正・退任・兼務確認" }));
    await user.type(
      screen.getByLabelText(/訂正後の終了日（退任日・任意）/, { selector: "input" }),
      "2026-06-30",
    );
    await user.click(screen.getByRole("combobox", { name: "他法人兼務申告・確認" }));
    await user.click(screen.getByRole("option", { name: "管理者確認済み" }));
    await user.click(screen.getByRole("button", { name: "就任更新を保存" }));

    await waitFor(() =>
      expect(
        requests.find((req) => req.pathname === "/api/tenant/staff/staff-1/appointments/appt-1")
          ?.body,
      ).toMatchObject({
        store_id: "store-1",
        valid_to: "2026-06-30",
        tenure_to: "2026-12-31",
        declaration: "confirmed",
      }),
    );
    expect(onMutated).toHaveBeenCalled();

    rerender(
      <UserDetailTwoPane
        mode="corporation_viewer"
        userId="user-1"
        staffId="staff-1"
        fullName="鈴木 花子"
        loginId="suzuki01"
        email={null}
        active={true}
        validUntil={null}
        corporationRole="viewer"
        jobTitleName="薬剤師"
        initialStoreId="store-1"
        targetAccess={sampleAccess}
        availableStores={sampleStores}
        appointments={sampleAppointments}
        securityOfficer={null}
      />,
    );

    expect(screen.getByText("他法人兼務申告あり")).toBeVisible();
    expect(screen.queryByRole("button", { name: "訂正・退任・兼務確認" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "管理薬剤師に任命" })).not.toBeInTheDocument();
  });
});
