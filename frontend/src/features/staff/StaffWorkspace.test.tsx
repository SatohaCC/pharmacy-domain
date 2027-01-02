import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { StaffWorkspace } from "./StaffWorkspace";

const replaceMock = vi.fn();

function LandingCacheProbe({ onFetch }: { onFetch: () => void }) {
  const query = useAppQuery({
    queryKey: ["tenant", "stores", "landing", "user-admin"],
    queryFn: async () => {
      onFetch();
      return "landing";
    },
    staleTime: Number.POSITIVE_INFINITY,
  });
  return <div data-testid="landing-cache-probe">{query.data}</div>;
}

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
  }),
}));

const tenantAdminUser = {
  id: "user-admin",
  email: null,
  login_id: "admin",
  display_name: "法人 管理者",
  affiliation_type: "tenant",
  tenant_id: "corp-a",
  roles: ["tenant_admin"],
  status: "active",
  created_at: "2026-11-26T00:00:00Z",
  updated_at: "2026-11-26T00:00:00Z",
};

const corpAdminAccess = {
  user_id: "user-admin",
  staff_id: "staff-admin",
  login_id: "admin",
  family_name: "法人",
  given_name: "管理者",
  active: true,
  admin_tier: "corporation_admin",
  is_corporation_admin: true,
  managed_store_ids: [],
  managed_stores: [],
  job_title_id: null,
  job_title_name: null,
  permissions: [],
};

const sampleJobTitles = [
  {
    id: "jt-pharm",
    name: "薬剤師",
    system_key: "pharmacist",
    default_operations: [
      "medication_history_read",
      "medication_history_write",
      "personal_settings_manage",
    ],
    created_at: "2026-11-26T00:00:00Z",
    updated_at: "2026-11-26T00:00:00Z",
  },
  {
    id: "jt-clerk",
    name: "事務",
    system_key: "clerk",
    default_operations: ["medication_history_read"],
    created_at: "2026-11-26T00:00:00Z",
    updated_at: "2026-11-26T00:00:00Z",
  },
];

describe("StaffWorkspace のアクセス制御と埋め込みログイン廃止", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    replaceMock.mockReset();
  });

  it("未認証（401）では埋め込みログインを表示せず /login?next=%2Ftenant%2Fstaff へ遷移する", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ code: "UNAUTHORIZED", detail: "unauthorized" }), {
        status: 401,
      }),
    );

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login?next=%2Ftenant%2Fstaff");
    });
    expect(screen.queryByRole("form", { name: "法人ログイン" })).not.toBeInTheDocument();
  });

  it("ベンダーセッションではスタッフ管理画面を表示せず /login?next=%2Ftenant%2Fstaff へ遷移する", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      Response.json({
        id: "vendor-1",
        email: "admin@vendor.example.com",
        login_id: null,
        display_name: "ベンダー管理者",
        affiliation_type: "vendor",
        tenant_id: null,
        roles: ["vendor_admin"],
        status: "active",
        created_at: "2026-11-26T00:00:00Z",
        updated_at: "2026-11-26T00:00:00Z",
      }),
    );

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login?next=%2Ftenant%2Fstaff");
    });
    expect(screen.queryByRole("heading", { name: "スタッフ登録" })).not.toBeInTheDocument();
  });

  it("法人管理者が職種を選択すると既定権限が初期選択表示され、確認後に個人権限として保存できる", async () => {
    const user = userEvent.setup();
    const postStaffBodies: unknown[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAdminUser);
      if (url.endsWith("/api/tenant/access/me")) return Response.json(corpAdminAccess);
      if (url.endsWith("/api/tenant/access/job-titles")) return Response.json(sampleJobTitles);
      if (url.endsWith("/api/tenant/access/accounts")) return Response.json([corpAdminAccess]);
      if (url.endsWith("/api/tenant/access/audit-logs")) return Response.json([]);
      if (url.endsWith("/api/tenant/staff/appointment-stores")) {
        return Response.json([{ id: "store-a", name: "A店" }]);
      }
      if (url.endsWith("/api/tenant/staff") && method === "GET") return Response.json([]);
      if (url.endsWith("/api/tenant/staff") && method === "POST") {
        postStaffBodies.push(JSON.parse(String(init?.body ?? "{}")));
        return Response.json(
          {
            id: "staff-new",
            user_id: "user-new",
            family_name: "佐藤",
            given_name: "花子",
            contact: null,
            active: true,
            valid_until: null,
          },
          { status: 201 },
        );
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    const form = await screen.findByRole("form", { name: "スタッフ登録" });
    await user.type(screen.getByLabelText(/名字/), "佐藤");
    await user.type(screen.getByLabelText(/名前/), "花子");
    await user.type(screen.getByLabelText(/ユーザーID/), "sato-hanako");
    await user.type(screen.getByLabelText(/初期パスワード/), "TenantExample123!");

    // 職種「薬剤師」を選択すると、既定の 3 操作が初期選択表示される。
    await user.click(within(form).getByRole("combobox", { name: "職種" }));
    await user.click(await screen.findByRole("option", { name: "薬剤師" }));

    await user.click(within(form).getByRole("checkbox", { name: "A店" }));
    expect(within(form).getByRole("checkbox", { name: "薬歴閲覧" })).toBeChecked();
    expect(within(form).getByRole("checkbox", { name: "薬歴記載" })).toBeChecked();
    expect(within(form).getByRole("checkbox", { name: "個人設定変更" })).toBeChecked();
    expect(within(form).getByRole("checkbox", { name: "薬歴確定" })).not.toBeChecked();

    await user.click(within(form).getByRole("button", { name: "スタッフを登録" }));
    await waitFor(() => expect(postStaffBodies).toHaveLength(1));
    expect(postStaffBodies[0]).toMatchObject({
      login_id: "sato-hanako",
      admin_role: "none",
      job_title_id: "jt-pharm",
      initial_permissions: [
        { operation: "medication_history_read", target_scope: "store", store_id: "store-a" },
        { operation: "medication_history_write", target_scope: "store", store_id: "store-a" },
        { operation: "personal_settings_manage", target_scope: "self" },
      ],
    });
  }, 15_000);

  it("店舗一覧の取得に失敗した場合は操作権限の一括保存ボタンを無効化する", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAdminUser);
      if (url.endsWith("/api/tenant/access/me")) return Response.json(corpAdminAccess);
      if (url.endsWith("/api/tenant/access/job-titles")) return Response.json(sampleJobTitles);
      if (url.endsWith("/api/tenant/access/accounts")) return Response.json([corpAdminAccess]);
      if (url.endsWith("/api/tenant/access/audit-logs")) return Response.json([]);
      if (url.endsWith("/api/tenant/staff/appointment-stores")) {
        return new Response(JSON.stringify({ code: "SERVER_ERROR", detail: "store error" }), {
          status: 500,
        });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    const accountSummary = await screen.findByText(/法人 管理者（法人管理者）/);
    await user.click(accountSummary);
    expect(screen.getByRole("button", { name: "確認して操作権限を保存" })).toBeDisabled();
  });

  it("職種既定値の既存アカウント反映後にアカウント権限UIが即座に同期される", async () => {
    const user = userEvent.setup();
    let clerkOps = ["medication_history_read"];
    let applied = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAdminUser);
      if (url.endsWith("/api/tenant/access/me")) return Response.json(corpAdminAccess);
      if (url.endsWith("/api/tenant/access/job-titles")) {
        return Response.json([
          {
            ...sampleJobTitles[1],
            default_operations: clerkOps,
          },
        ]);
      }
      if (url.endsWith("/api/tenant/access/accounts")) {
        return Response.json([
          {
            user_id: "user-clerk",
            staff_id: "staff-clerk",
            login_id: "clerk-01",
            family_name: "鈴木",
            given_name: "一郎",
            active: true,
            admin_tier: "store_user",
            is_corporation_admin: false,
            managed_store_ids: [],
            managed_stores: [],
            job_title_id: "jt-clerk",
            job_title_name: "事務",
            permissions: applied
              ? [
                  {
                    id: "p1",
                    operation: "medication_history_read",
                    target_scope: "store",
                    store_id: "store-a",
                    store_name: "A店",
                    conditions: {},
                    granted_by: "user-admin",
                    granted_at: "2026-12-01T00:00:00Z",
                  },
                  {
                    id: "p2",
                    operation: "medication_history_write",
                    target_scope: "store",
                    store_id: "store-a",
                    store_name: "A店",
                    conditions: {},
                    granted_by: "user-admin",
                    granted_at: "2026-12-01T00:00:00Z",
                  },
                ]
              : [
                  {
                    id: "p1",
                    operation: "medication_history_read",
                    target_scope: "store",
                    store_id: "store-a",
                    store_name: "A店",
                    conditions: {},
                    granted_by: "user-admin",
                    granted_at: "2026-12-01T00:00:00Z",
                  },
                ],
          },
        ]);
      }
      if (url.endsWith("/api/tenant/access/audit-logs")) return Response.json([]);
      if (url.endsWith("/api/tenant/staff/appointment-stores")) {
        return Response.json([{ id: "store-a", name: "A店" }]);
      }
      if (url.endsWith("/api/tenant/staff") && method === "GET") return Response.json([]);
      if (url.endsWith("/api/tenant/access/job-titles/jt-clerk/apply-defaults")) {
        clerkOps = ["medication_history_read", "medication_history_write"];
        applied = true;
        return Response.json({
          job_title_id: "jt-clerk",
          updated_user_ids: ["user-clerk"],
          granted_count: 1,
          revoked_count: 0,
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    const accountSummary = await screen.findByText(/鈴木 一郎（店舗一般利用者・事務）/);
    await user.click(accountSummary);
    const accountDetails = accountSummary.closest("details");
    expect(accountDetails).not.toBeNull();
    if (!accountDetails) return;
    expect(within(accountDetails).getByRole("checkbox", { name: "薬歴記載" })).not.toBeChecked();

    const jtSummary = screen.getByText(/事務（既定:/);
    await user.click(jtSummary);
    await user.click(screen.getByRole("button", { name: "既存アカウントへ既定権限を反映" }));
    await waitFor(() => {
      expect(screen.getByText(/既存アカウント 1 件へ反映しました/)).toBeVisible();
    });
    await waitFor(() => {
      expect(within(accountDetails).getByRole("checkbox", { name: "薬歴記載" })).toBeChecked();
    });
  });

  it("店舗管理者が store_settings_manage 付与済みアカウントの自店舗権限を保存しても store_settings_manage を送信しない", async () => {
    const user = userEvent.setup();
    const syncBodies: unknown[] = [];

    const storeAdminAccess = {
      ...corpAdminAccess,
      user_id: "user-sa",
      admin_tier: "store_admin",
      is_corporation_admin: false,
      managed_store_ids: ["store-a"],
      managed_stores: [{ id: "store-a", name: "A店" }],
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...tenantAdminUser, id: "user-sa", roles: [] });
      }
      if (url.endsWith("/api/tenant/access/me")) return Response.json(storeAdminAccess);
      if (url.endsWith("/api/tenant/access/job-titles")) return Response.json(sampleJobTitles);
      if (url.endsWith("/api/tenant/access/accounts")) {
        return Response.json([
          {
            user_id: "user-target",
            staff_id: "staff-target",
            login_id: "target-01",
            family_name: "対象",
            given_name: "花子",
            active: true,
            admin_tier: "store_admin",
            is_corporation_admin: false,
            managed_store_ids: ["store-a"],
            managed_stores: [{ id: "store-a", name: "A店" }],
            job_title_id: null,
            job_title_name: null,
            permissions: [
              {
                id: "p-settings",
                operation: "store_settings_manage",
                target_scope: "store",
                store_id: "store-a",
                store_name: "A店",
                conditions: {},
                granted_by: "user-admin",
                granted_at: "2026-12-01T00:00:00Z",
              },
            ],
          },
        ]);
      }
      if (url.endsWith("/api/tenant/access/audit-logs")) return Response.json([]);
      if (
        url.endsWith("/api/tenant/access/accounts/user-target/permissions/sync") &&
        method === "POST"
      ) {
        syncBodies.push(JSON.parse(String(init?.body ?? "{}")));
        return Response.json({
          user_id: "user-target",
          staff_id: "staff-target",
          login_id: "target-01",
          family_name: "対象",
          given_name: "花子",
          active: true,
          admin_tier: "store_admin",
          is_corporation_admin: false,
          managed_store_ids: ["store-a"],
          managed_stores: [{ id: "store-a", name: "A店" }],
          job_title_id: null,
          job_title_name: null,
          permissions: [],
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    const summary = await screen.findByText(/対象 花子（店舗管理者）/);
    await user.click(summary);
    await user.click(screen.getByRole("checkbox", { name: "薬歴閲覧" }));
    await user.click(screen.getByRole("button", { name: "A店の権限を保存" }));

    await waitFor(() => expect(syncBodies).toHaveLength(1));
    expect(syncBodies[0]).toEqual({
      permissions: [
        { operation: "medication_history_read", target_scope: "store", store_id: "store-a" },
      ],
      scope_store_id: "store-a",
    });
  });

  it("店舗0件の法人でも職種の既存アカウントへの既定権限反映を実行できる", async () => {
    const user = userEvent.setup();
    const applyBodies: unknown[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAdminUser);
      if (url.endsWith("/api/tenant/access/me")) return Response.json(corpAdminAccess);
      if (url.endsWith("/api/tenant/staff/appointment-stores")) return Response.json([]);
      if (url.endsWith("/api/tenant/staff") && method === "GET") return Response.json([]);
      if (url.endsWith("/api/tenant/access/job-titles")) return Response.json(sampleJobTitles);
      if (url.endsWith("/api/tenant/access/accounts")) return Response.json([]);
      if (url.endsWith("/api/tenant/access/audit-logs")) return Response.json([]);
      if (
        url.endsWith("/api/tenant/access/job-titles/jt-clerk/apply-defaults") &&
        method === "POST"
      ) {
        applyBodies.push(JSON.parse(String(init?.body ?? "{}")));
        return Response.json({
          job_title_id: "jt-clerk",
          updated_user_ids: ["user-1"],
          granted_count: 1,
          revoked_count: 0,
        });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    const jtSummary = await screen.findByText(/事務（既定:/);
    await user.click(jtSummary);
    const jtDetails = jtSummary.closest("details");
    expect(jtDetails).not.toBeNull();
    if (!jtDetails) return;
    expect(
      within(jtDetails).getByText(
        "登録済み店舗がないため、対象職種の既存アカウントに対して個人設定変更の既定権限を反映します。",
      ),
    ).toBeVisible();
    await user.click(
      within(jtDetails).getByRole("button", { name: "既存アカウントへ既定権限を反映" }),
    );

    await waitFor(() => expect(applyBodies).toHaveLength(1));
    expect(applyBodies[0]).toEqual({ target_user_ids: [], store_ids: [] });
  });

  it("スタッフ登録・編集で利用終了日を入力・送信でき、一覧に利用終了日が表示される", async () => {
    const user = userEvent.setup();
    const postBodies: unknown[] = [];
    const patchBodies: unknown[] = [];
    let staffList = [
      {
        id: "staff-1",
        user_id: "user-1",
        family_name: "既存",
        given_name: "太郎",
        contact: null,
        active: true,
        valid_until: "2026-07-31",
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAdminUser);
      if (url.endsWith("/api/tenant/access/me")) return Response.json(corpAdminAccess);
      if (url.endsWith("/api/tenant/access/job-titles")) return Response.json(sampleJobTitles);
      if (url.endsWith("/api/tenant/access/accounts")) return Response.json([corpAdminAccess]);
      if (url.endsWith("/api/tenant/access/audit-logs")) return Response.json([]);
      if (url.endsWith("/api/tenant/staff/appointment-stores")) return Response.json([]);
      if (url.endsWith("/api/tenant/staff") && method === "GET") return Response.json(staffList);
      if (url.endsWith("/api/tenant/staff") && method === "POST") {
        const parsed: {
          family_name: string;
          given_name: string;
          contact: null;
          valid_until: string;
        } = JSON.parse(String(init?.body ?? "{}"));
        postBodies.push(parsed);
        const created = {
          id: "staff-2",
          user_id: "user-2",
          family_name: parsed.family_name,
          given_name: parsed.given_name,
          contact: parsed.contact,
          active: true,
          valid_until: parsed.valid_until,
        };
        staffList = [...staffList, created];
        return Response.json(created, { status: 201 });
      }
      if (url.endsWith("/api/tenant/staff/staff-1") && method === "PATCH") {
        const parsed: { valid_until: string } = JSON.parse(String(init?.body ?? "{}"));
        patchBodies.push(parsed);
        const current = staffList[0];
        if (!current) return Response.json({}, { status: 404 });
        const updated = { ...current, valid_until: parsed.valid_until };
        staffList = [updated, ...staffList.slice(1)];
        return Response.json(updated);
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    expect(await screen.findByText(/既存 太郎（利用中・利用終了日: 2026-07-31）/)).toBeVisible();

    const regForm = screen.getByRole("form", { name: "スタッフ登録" });
    await user.type(within(regForm).getByLabelText(/名字/), "実習");
    await user.type(within(regForm).getByLabelText(/名前/), "花子");
    await user.type(within(regForm).getByLabelText(/ユーザーID/), "intern-01");
    await user.type(within(regForm).getByLabelText(/初期パスワード/), "TenantExample123!");
    await user.type(within(regForm).getByLabelText(/利用終了日/), "2026-08-31");
    await user.click(within(regForm).getByRole("button", { name: "スタッフを登録" }));

    await waitFor(() => expect(postBodies).toHaveLength(1));
    expect(postBodies[0]).toMatchObject({
      login_id: "intern-01",
      valid_until: "2026-08-31",
    });

    const editSummary = screen.getByText(/既存 太郎（利用中・利用終了日: 2026-07-31）/);
    await user.click(editSummary);
    const editForm = screen.getByRole("form", { name: "既存 太郎の基本情報" });
    const editDateInput = within(editForm).getByLabelText(/利用終了日/);
    await user.clear(editDateInput);
    await user.type(editDateInput, "2026-09-15");
    await user.click(within(editForm).getByRole("button", { name: "基本情報を保存" }));

    await waitFor(() => expect(patchBodies).toHaveLength(1));
    expect(patchBodies[0]).toMatchObject({ valid_until: "2026-09-15" });
  });

  it("法人一般者（閲覧専用）ではスタッフ・職種・権限を閲覧専用で表示し編集UIを出さない", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) {
        return Response.json({ ...tenantAdminUser, roles: ["tenant_viewer"] });
      }
      if (url.endsWith("/api/tenant/access/me")) {
        return Response.json({
          ...corpAdminAccess,
          admin_tier: "corporation_viewer",
          is_corporation_admin: false,
          is_corporation_viewer: true,
        });
      }
      if (url.endsWith("/api/tenant/access/job-titles")) {
        return Response.json(sampleJobTitles);
      }
      if (url.endsWith("/api/tenant/access/accounts")) {
        return Response.json([
          {
            ...corpAdminAccess,
            user_id: "user-2",
            staff_id: "staff-2",
            login_id: "viewer-target",
            family_name: "閲覧対象",
            given_name: "花子",
            admin_tier: "store_user",
            is_corporation_admin: false,
            job_title_id: "jt-pharm",
            job_title_name: "薬剤師",
          },
        ]);
      }
      if (url.endsWith("/api/tenant/staff")) {
        return Response.json([
          {
            id: "staff-2",
            user_id: "user-2",
            family_name: "閲覧対象",
            given_name: "花子",
            contact: null,
            active: true,
            valid_until: null,
          },
        ]);
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    expect(
      await screen.findByText("法人一般者（閲覧専用）はスタッフ・権限の変更を行えません。"),
    ).toBeVisible();
    expect(await screen.findByText(/閲覧対象 花子（利用中）/)).toBeVisible();
    expect(await screen.findByRole("link", { name: "閲覧対象 花子" })).toHaveAttribute(
      "href",
      "/tenant/staff/user-2?from=users",
    );
    expect(screen.getByText(/（店舗一般利用者・薬剤師）/)).toBeVisible();
    expect(
      await screen.findByText(/薬剤師（既定: 薬歴閲覧・薬歴記載・個人設定変更）/),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "スタッフを登録" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "基本情報を保存" })).not.toBeInTheDocument();
  });

  it("一括権限保存時に一時権限の valid_from / valid_to を保持して送信する", async () => {
    const user = userEvent.setup();
    const syncBodies: unknown[] = [];
    const landingFetch = vi.fn();
    const targetAccount = {
      ...corpAdminAccess,
      user_id: "user-temp",
      staff_id: "staff-temp",
      login_id: "temp-staff",
      family_name: "応援",
      given_name: "花子",
      admin_tier: "store_user" as const,
      is_corporation_admin: false,
      permissions: [
        {
          id: "perm-temp",
          operation: "medication_history_read" as const,
          target_scope: "store" as const,
          store_id: "store-1",
          store_name: "さくら本店",
          conditions: {},
          valid_from: "2027-01-10",
          valid_to: "2027-01-20",
          granted_by: "user-admin",
          granted_at: "2026-12-01T00:00:00Z",
        },
      ],
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAdminUser);
      if (url.endsWith("/api/tenant/access/me")) return Response.json(corpAdminAccess);
      if (url.endsWith("/api/tenant/access/job-titles")) return Response.json(sampleJobTitles);
      if (url.endsWith("/api/tenant/access/accounts")) return Response.json([targetAccount]);
      if (url.endsWith("/api/tenant/access/audit-logs")) return Response.json([]);
      if (url.endsWith("/api/tenant/staff/appointment-stores")) {
        return Response.json([{ id: "store-1", name: "さくら本店" }]);
      }
      if (url.endsWith("/api/tenant/staff")) return Response.json([]);
      if (
        url.endsWith("/api/tenant/access/accounts/user-temp/permissions/sync") &&
        method === "POST"
      ) {
        syncBodies.push(JSON.parse(String(init?.body ?? "{}")));
        return Response.json(targetAccount);
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <>
          <StaffWorkspace />
          <LandingCacheProbe onFetch={landingFetch} />
        </>
      </QueryProvider>,
    );

    await user.click(await screen.findByText(/応援 花子（店舗一般利用者）/));
    await user.click(screen.getByRole("button", { name: "確認して操作権限を保存" }));

    await waitFor(() => expect(syncBodies).toHaveLength(1));
    await waitFor(() => expect(landingFetch).toHaveBeenCalledTimes(2));
    expect(syncBodies[0]).toEqual({
      permissions: [
        {
          operation: "medication_history_read",
          target_scope: "store",
          store_id: "store-1",
          valid_from: "2027-01-10",
          valid_to: "2027-01-20",
        },
      ],
      scope_store_id: null,
    });
  });

  it("スタッフ登録と仮パスワード再設定で安全なパスワード自動生成ボタンが使える", async () => {
    const user = userEvent.setup();
    const postBodies: Array<{ password?: string }> = [];
    const resetBodies: Array<{ password?: string }> = [];
    const staffList = [
      {
        id: "staff-1",
        user_id: "user-1",
        family_name: "既存",
        given_name: "太郎",
        contact: null,
        active: true,
        valid_until: null,
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = init?.method ?? "GET";
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAdminUser);
      if (url.endsWith("/api/tenant/access/me")) return Response.json(corpAdminAccess);
      if (url.endsWith("/api/tenant/access/job-titles")) return Response.json(sampleJobTitles);
      if (url.endsWith("/api/tenant/access/accounts")) return Response.json([corpAdminAccess]);
      if (url.endsWith("/api/tenant/access/audit-logs")) return Response.json([]);
      if (url.endsWith("/api/tenant/appointments/stores")) return Response.json([]);
      if (url.endsWith("/api/tenant/staff") && method === "GET") return Response.json(staffList);
      if (url.endsWith("/api/tenant/staff") && method === "POST") {
        postBodies.push(JSON.parse(String(init?.body ?? "{}")));
        return Response.json(
          {
            id: "staff-2",
            user_id: "user-2",
            family_name: "新規",
            given_name: "花子",
            contact: null,
            active: true,
            valid_until: null,
          },
          { status: 201 },
        );
      }
      if (url.endsWith("/api/tenant/staff/staff-1/reset-password") && method === "POST") {
        resetBodies.push(JSON.parse(String(init?.body ?? "{}")));
        return new Response(null, { status: 204 });
      }
      return Response.json({});
    });

    render(
      <QueryProvider>
        <StaffWorkspace />
      </QueryProvider>,
    );

    expect(await screen.findByText(/既存 太郎（利用中）/)).toBeVisible();

    const regForm = screen.getByRole("form", { name: "スタッフ登録" });
    await user.type(within(regForm).getByLabelText(/名字/), "新規");
    await user.type(within(regForm).getByLabelText(/名前/), "花子");
    await user.type(within(regForm).getByLabelText(/ユーザーID/), "new-staff-01");
    await user.click(within(regForm).getByRole("button", { name: "安全なパスワードを自動生成" }));
    const regPassword = (within(regForm).getByLabelText(/初期パスワード/) as HTMLInputElement)
      .value;
    expect(regPassword.length).toBeGreaterThanOrEqual(13);
    await user.click(within(regForm).getByRole("button", { name: "スタッフを登録" }));
    await waitFor(() => expect(postBodies).toHaveLength(1));
    expect(postBodies[0]?.password).toBe(regPassword);

    await user.click(screen.getByText(/既存 太郎（利用中）/));
    const resetForm = screen.getByRole("form", { name: "既存 太郎のパスワード再設定" });
    await user.click(within(resetForm).getByRole("button", { name: "安全なパスワードを自動生成" }));
    const resetPassword = (
      within(resetForm).getByLabelText(/新しい仮パスワード/) as HTMLInputElement
    ).value;
    expect(resetPassword.length).toBeGreaterThanOrEqual(13);
    await user.click(within(resetForm).getByRole("button", { name: "仮パスワードを再設定" }));
    await waitFor(() => expect(resetBodies).toHaveLength(1));
    expect(resetBodies[0]?.password).toBe(resetPassword);
  });
});
