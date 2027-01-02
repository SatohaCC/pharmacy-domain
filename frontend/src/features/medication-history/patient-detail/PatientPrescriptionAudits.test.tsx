import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AuthUser } from "@/features/auth/schemas";
import { TenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PatientDetailContainer } from "./PatientDetailContainer";
import { PatientPrescriptionAuditsPanel } from "./PatientPrescriptionAuditsPanel";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/patients/pat_830000000001",
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const PATIENT_REF = "pat_830000000001";
const RECEPTION_REF = "cev_830000000002";

const tenantAuthUser: AuthUser = {
  id: "user-pharmacist-1",
  email: null,
  login_id: "pharmacist1",
  display_name: "担当 薬剤師",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: ["tenant_viewer"],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

function renderPatientDetail() {
  return render(
    <QueryProvider>
      <TenantConsoleContext.Provider
        value={{
          currentUser: tenantAuthUser,
          adminTier: "store_user",
          hasAccessibleStores: true,
          canOpenTraining: false,
          activeStoreId: "store-a",
          isLoggingOut: false,
          onLogout: vi.fn(),
          onSelectStore: vi.fn(),
          handleSessionExpired: vi.fn(),
        }}
      >
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </TenantConsoleContext.Provider>
    </QueryProvider>,
  );
}

function storeLandingResponse({ readOnly = false }: { readOnly?: boolean } = {}) {
  return Response.json({
    admin_tier: "store_user",
    is_corporation_admin: false,
    recommended_route: "/tenant/stores/store-a",
    empty_state_kind: "none",
    stores: [
      {
        id: "store-a",
        name: "さくら本店",
        access_mode: readOnly ? "read_only" : "full",
        permissions: readOnly
          ? ["medication_history_read"]
          : ["medication_history_read", "medication_history_write"],
        business_status: readOnly ? "suspended" : "open",
        closed_store_view_enabled: readOnly,
        is_store_admin: false,
      },
      {
        id: "store-b",
        name: "さくら支店",
        access_mode: "full",
        permissions: ["medication_history_read"],
        business_status: "open",
        closed_store_view_enabled: false,
        is_store_admin: false,
      },
    ],
  });
}

function defaultDisplaySettingsResponse() {
  return Response.json({
    footer_display: [
      { key: "timeline", visible: true },
      { key: "summary", visible: true },
      { key: "inquiry", visible: true },
      { key: "prescription_matrix", visible: true },
      { key: "medication_usage_history", visible: true },
      { key: "lab_result", visible: true },
      { key: "prescription_audit", visible: true },
    ],
    footer_source: "default",
    masters: {
      lab_items: [],
      questionnaire_items: [],
      current_entry_fields: [],
    },
  });
}

function eventTypesResponse() {
  return Response.json([{ id: "prescription", name: "処方箋受付", custom: false, active: true }]);
}

function patientDetailResponse() {
  const latestEvent = {
    id: "event-latest",
    public_ref: RECEPTION_REF,
    store_id: "store-a",
    store_name: "さくら本店",
    event_type_id: "prescription",
    event_type_name: "処方箋受付",
    occurred_at: "2027-01-15T11:00:00+09:00",
    version: 1,
    settings: {
      corporation_version: null,
      store_version: null,
      checklist: ["SOAP"],
      nsips_change_policy: "reopen",
    },
    draft: { SOAP: "最新の服薬指導メモ" },
    author_id: "user-pharmacist-1",
    confirmed_by: "user-pharmacist-1",
    confirmed_at: "2027-01-15T11:10:00+09:00",
    draft_on_behalf_of_user_id: null,
    nsips_receipt_version: null,
    reopen_pending: false,
    nsips_change_visible: false,
    scheduled_at: null,
    progress_status: "confirmed",
    is_future_scheduled: false,
    dispensed_medications: [],
    clinical_profile_snapshot: null,
    effective_entries: { SOAP: "最新の服薬指導メモ" },
    has_confirmed_revisions: false,
  };
  return Response.json({
    profile: {
      public_ref: PATIENT_REF,
      full_name: "監査 太郎",
      full_name_kana: "カンサ タロウ",
      birth_date: "1990-01-15",
      age: 37,
      sex: "male",
      last_visit_date: "2027-01-15",
      height_cm: "170.0",
      weight_kg: "65.0",
      address: "東京都千代田区1-1",
      phone: "03-1111-2222",
      allergies: [],
      adverse_reactions: [],
      concomitant_medications: [],
      has_ongoing_precaution: false,
      version: 1,
    },
    latest_event_ref: RECEPTION_REF,
    selected_event: latestEvent,
    is_viewing_past_reception: false,
    events: [latestEvent],
    total_count: 1,
    page: 1,
    page_size: 50,
    has_next: false,
    history_order: "newest_first",
  });
}

type MockInquiry = {
  id: string;
  audit_id: string;
  inquired_at: string;
  inquiry_content: string;
  response_content: string | null;
  prescription_changed: boolean;
  recorded_at: string;
};

type MockAudit = {
  id: string;
  reception_ref: string;
  store_id: string;
  store_name: string;
  audited_at: string;
  interaction_status: "no_issue" | "needs_caution" | "concern";
  duplication_status: "no_issue" | "needs_caution" | "concern";
  contraindication_status: "no_issue" | "needs_caution" | "concern";
  confirmation_summary: string;
  recorded_at: string;
  inquiries: MockInquiry[];
};

function prescriptionAuditsResponse({
  items,
  totalCount = items.length,
  page = 1,
  pageSize = 50,
  hasNext = false,
}: {
  items: MockAudit[];
  totalCount?: number;
  page?: number;
  pageSize?: number;
  hasNext?: boolean;
}) {
  return Response.json({
    patient_ref: PATIENT_REF,
    items,
    total_count: totalCount,
    page,
    page_size: pageSize,
    has_next: hasNext,
  });
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
});

describe("患者詳細フッター「処方監査」（Issue #830）", () => {
  it("AC-01/02/06: フッター7項目表示・処方監査登録・疑義照会連動・禁止識別子非露出を検証する", async () => {
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const user = userEvent.setup();
    const rows: MockAudit[] = [
      {
        id: "audit-1",
        reception_ref: RECEPTION_REF,
        store_id: "store-a",
        store_name: "さくら本店",
        audited_at: "2027-01-15T10:30:00+09:00",
        interaction_status: "no_issue",
        duplication_status: "needs_caution",
        contraindication_status: "no_issue",
        confirmation_summary: "相互作用・禁忌なし、重複を口頭確認済み",
        recorded_at: "2027-01-15T10:31:00+09:00",
        inquiries: [],
      },
      {
        id: "audit-2",
        reception_ref: "cev_830000000001",
        store_id: "store-b",
        store_name: "さくら支店",
        audited_at: "2027-01-10T09:00:00+09:00",
        interaction_status: "no_issue",
        duplication_status: "no_issue",
        contraindication_status: "no_issue",
        confirmation_summary: "他店舗の監査記録",
        recorded_at: "2027-01-10T09:05:00+09:00",
        inquiries: [],
      },
    ];
    const requestedUrls: string[] = [];
    const registerPayloads: Record<string, unknown>[] = [];
    const inquiryPayloads: Record<string, unknown>[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      requestedUrls.push(`${method} ${url}`);
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/prescription-audits/audit-1/inquiries`)) {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        inquiryPayloads.push(body);
        const createdInquiry: MockInquiry = {
          id: "inq-created",
          audit_id: "audit-1",
          inquired_at: String(body.inquired_at ?? "2027-01-15T10:40:00+09:00"),
          inquiry_content: String(body.inquiry_content ?? ""),
          response_content:
            body.response_content !== undefined && body.response_content !== null
              ? String(body.response_content)
              : null,
          prescription_changed: Boolean(body.prescription_changed),
          recorded_at: "2027-01-15T10:41:00+09:00",
        };
        rows[0]?.inquiries.unshift(createdInquiry);
        return Response.json(createdInquiry, { status: 201 });
      }
      if (url.includes(`/patients/${PATIENT_REF}/prescription-audits`) && method === "POST") {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        registerPayloads.push(body);
        const created: MockAudit = {
          id: "audit-new",
          reception_ref: String(body.reception_ref ?? RECEPTION_REF),
          store_id: "store-a",
          store_name: "さくら本店",
          audited_at: String(body.audited_at ?? "2027-01-15T11:20:00+09:00"),
          interaction_status:
            (body.interaction_status as MockAudit["interaction_status"]) ?? "no_issue",
          duplication_status:
            (body.duplication_status as MockAudit["duplication_status"]) ?? "no_issue",
          contraindication_status:
            (body.contraindication_status as MockAudit["contraindication_status"]) ?? "no_issue",
          confirmation_summary: String(body.confirmation_summary ?? ""),
          recorded_at: "2027-01-15T11:21:00+09:00",
          inquiries: [],
        };
        rows.unshift(created);
        return Response.json(created, { status: 201 });
      }
      if (url.includes(`/patients/${PATIENT_REF}/prescription-audits`)) {
        return prescriptionAuditsResponse({ items: rows });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    const { container } = renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });

    // フッターに7項目が表示され、残る切り出し1機能（残薬確認）は非表示。
    expect(
      within(footerBar)
        .getAllByRole("tab")
        .map((tab) => tab.textContent?.trim()),
    ).toEqual([
      "タイムライン",
      "サマリー",
      "問診・薬歴入力",
      "過去処方マトリクス",
      "使用薬剤履歴",
      "検査値",
      "処方監査",
    ]);
    expect(screen.queryByRole("tab", { name: "残薬確認" })).toBeNull();

    await user.click(within(footerBar).getByRole("tab", { name: "処方監査" }));

    // 一覧テーブルに監査日・確認内容・記録店舗が表示され、他店舗行には照会ボタンを出さない。
    const auditTable = await within(centerRegion).findByRole("table", { name: "処方監査履歴" });
    const bodyRows = within(auditTable).getAllByRole("row").slice(1);
    expect(bodyRows).toHaveLength(2);
    expect(bodyRows[0]?.textContent).toContain("2027-01-15");
    expect(bodyRows[0]?.textContent).toContain("相互作用・禁忌なし、重複を口頭確認済み");
    expect(bodyRows[0]?.textContent).toContain("さくら本店");
    expect(bodyRows[1]?.textContent).toContain("2027-01-10");
    expect(bodyRows[1]?.textContent).toContain("さくら支店");
    const ownRow = bodyRows[0];
    const otherRow = bodyRows[1];
    expect(ownRow).toBeDefined();
    expect(otherRow).toBeDefined();
    if (!ownRow || !otherRow) throw new Error("行が見つかりません。");
    expect(within(ownRow).getByRole("button", { name: "疑義照会を記録" })).toBeVisible();
    expect(within(otherRow).queryByRole("button", { name: "疑義照会を記録" })).toBeNull();

    // 疑義照会を連動記録する。
    await user.click(within(ownRow).getByRole("button", { name: "疑義照会を記録" }));
    const dialog = await screen.findByRole("dialog", { name: "疑義照会を連動記録" });
    const inquiredAtInput = within(dialog).getByLabelText("照会日時");
    await user.clear(inquiredAtInput);
    await user.type(inquiredAtInput, "2027-01-15T10:40");
    await user.type(
      within(dialog).getByRole("textbox", { name: "照会内容" }),
      "重複薬の継続可否を確認",
    );
    await user.type(
      within(dialog).getByRole("textbox", { name: "回答内容" }),
      "現行継続で回答受領",
    );
    await user.click(within(dialog).getByRole("button", { name: "疑義照会を保存" }));

    await waitFor(() => {
      expect(inquiryPayloads).toHaveLength(1);
    });
    expect(inquiryPayloads[0]).toMatchObject({
      inquiry_content: "重複薬の継続可否を確認",
      response_content: "現行継続で回答受領",
    });
    expect(await within(auditTable).findByText(/重複薬の継続可否を確認/)).toBeVisible();

    // 新規処方監査を登録する。
    const auditedAtInput = within(centerRegion).getByLabelText("監査日時");
    await user.clear(auditedAtInput);
    await user.type(auditedAtInput, "2027-01-15T11:20");
    await user.type(
      within(centerRegion).getByRole("textbox", { name: "確認内容" }),
      "新規受付の相互作用・重複・禁忌を確認",
    );
    await user.click(within(centerRegion).getByRole("button", { name: "処方監査を登録" }));

    await waitFor(() => {
      expect(registerPayloads).toHaveLength(1);
    });
    expect(registerPayloads[0]).toMatchObject({
      reception_ref: RECEPTION_REF,
      confirmation_summary: "新規受付の相互作用・重複・禁忌を確認",
    });

    // AC-06: 禁止識別子ラベル・内部患者IDが DOM や URL に露出しない。
    for (const label of ["内部患者ID", "レセコン患者番号", "頭書き番号", "保険記号番号"]) {
      expect(container.textContent).not.toContain(label);
    }
    for (const called of requestedUrls) {
      expect(called).not.toContain("patient_id=");
    }
    // 表示・照会・登録の3操作を1件で順に検証するため、並列実行時の負荷で既定の5秒を超えることがある。
  }, 15_000);

  it("AC-01: 閲覧専用店舗では処方監査の履歴のみ表示し登録フォーム・照会ボタンを表示しない", async () => {
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) {
        return storeLandingResponse({ readOnly: true });
      }
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/prescription-audits`)) {
        return prescriptionAuditsResponse({
          items: [
            {
              id: "audit-ro",
              reception_ref: RECEPTION_REF,
              store_id: "store-a",
              store_name: "さくら本店",
              audited_at: "2027-01-15T10:30:00+09:00",
              interaction_status: "no_issue",
              duplication_status: "no_issue",
              contraindication_status: "no_issue",
              confirmation_summary: "休止店舗の過去監査記録",
              recorded_at: "2027-01-15T10:31:00+09:00",
              inquiries: [],
            },
          ],
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "処方監査" }));

    const auditTable = await within(centerRegion).findByRole("table", { name: "処方監査履歴" });
    expect(auditTable.textContent).toContain("休止店舗の過去監査記録");
    expect(within(centerRegion).queryByRole("button", { name: "処方監査を登録" })).toBeNull();
    expect(within(centerRegion).queryByRole("button", { name: "疑義照会を記録" })).toBeNull();
  });

  it("AC-05: 50超過のページサイズ指定と前後ページ遷移で総件数と次ページ有無を反映する", async () => {
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const user = userEvent.setup();
    const requestedAuditUrls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/prescription-audits`)) {
        requestedAuditUrls.push(url);
        const parsed = new URL(url, "http://localhost");
        const page = Number(parsed.searchParams.get("page") ?? "1");
        const pageSize = Number(parsed.searchParams.get("page_size") ?? "50");
        if (pageSize >= 100) {
          return prescriptionAuditsResponse({
            items: Array.from({ length: 55 }, (_, idx) => ({
              id: `audit-u-${idx}`,
              reception_ref: `cev_83000030${String(idx).padStart(4, "0")}`,
              store_id: "store-a",
              store_name: "さくら本店",
              audited_at: "2027-01-15T10:00:00+09:00",
              interaction_status: "no_issue",
              duplication_status: "no_issue",
              contraindication_status: "no_issue",
              confirmation_summary: `全件表示監査-${idx}`,
              recorded_at: "2027-01-15T10:01:00+09:00",
              inquiries: [],
            })),
            totalCount: 55,
            page: 1,
            pageSize: 100,
            hasNext: false,
          });
        }
        return prescriptionAuditsResponse({
          items: [
            {
              id: `audit-p${page}`,
              reception_ref: RECEPTION_REF,
              store_id: "store-a",
              store_name: "さくら本店",
              audited_at: "2027-01-15T10:00:00+09:00",
              interaction_status: "no_issue",
              duplication_status: "no_issue",
              contraindication_status: "no_issue",
              confirmation_summary: `ページ${page}の監査記録`,
              recorded_at: "2027-01-15T10:01:00+09:00",
              inquiries: [],
            },
          ],
          totalCount: 55,
          page,
          pageSize,
          hasNext: page === 1,
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "処方監査" }));

    expect(await within(centerRegion).findByText("ページ1の監査記録")).toBeVisible();
    await user.click(within(centerRegion).getByRole("button", { name: "次のページへ" }));
    expect(await within(centerRegion).findByText("ページ2の監査記録")).toBeVisible();

    // 50超過（100件）の表示件数を指定すると 422 にならず 55 件全件を表示できる。
    const pageSizeInput = within(centerRegion).getByLabelText("表示件数");
    await user.clear(pageSizeInput);
    await user.type(pageSizeInput, "100");
    await user.click(within(centerRegion).getByRole("button", { name: "件数を適用" }));

    expect(await within(centerRegion).findByText("全件表示監査-54")).toBeVisible();
    expect(requestedAuditUrls.some((url) => url.includes("page_size=100"))).toBe(true);
  });

  // レビュー指摘対応（#830）の回帰テスト。

  function auditsPanelElement(selectedReceptionRef: string) {
    return (
      <QueryProvider>
        <PatientPrescriptionAuditsPanel
          storeId="store-a"
          patientRef={PATIENT_REF}
          userId="user-pharmacist-1"
          sessionRevision="rev-1"
          canWrite
          isReadOnly={false}
          selectedReceptionRef={selectedReceptionRef}
          selectedReceptionStoreId="store-a"
          enabled
        />
      </QueryProvider>
    );
  }

  function mockAuditsPanelFetch(posts: Record<string, unknown>[], urls: string[]) {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      urls.push(url);
      if (url.includes("/prescription-audits") && method === "POST") {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        posts.push(body);
        return Response.json(
          {
            id: "audit-new",
            reception_ref: String(body.reception_ref ?? ""),
            store_id: "store-a",
            store_name: "さくら本店",
            audited_at: String(body.audited_at ?? "2027-01-15T11:20:00+09:00"),
            interaction_status: body.interaction_status,
            duplication_status: body.duplication_status,
            contraindication_status: body.contraindication_status,
            confirmation_summary: String(body.confirmation_summary ?? ""),
            recorded_at: "2027-01-15T11:21:00+09:00",
            inquiries: [],
          },
          { status: 201 },
        );
      }
      if (url.includes("/prescription-audits")) {
        return Response.json({
          patient_ref: PATIENT_REF,
          items: [],
          total_count: 0,
          page: 1,
          page_size: 50,
          has_next: false,
        });
      }
      return Response.json([]);
    });
  }

  it("レビュー#1: 受付切替で下書きを破棄し、切替後の受付へ誤保存しない", async () => {
    const user = userEvent.setup();
    const posts: Record<string, unknown>[] = [];
    mockAuditsPanelFetch(posts, []);
    const otherReceptionRef = "cev_830000000003";
    const { rerender } = render(auditsPanelElement(RECEPTION_REF));

    const summaryInput = await screen.findByRole("textbox", { name: "確認内容" });
    await user.type(screen.getByLabelText("監査日時"), "2027-01-15T11:20");
    await user.type(summaryInput, "受付Aの下書き");

    rerender(auditsPanelElement(otherReceptionRef));
    expect(await screen.findByRole("textbox", { name: "確認内容" })).toHaveValue("");

    await user.type(screen.getByLabelText("監査日時"), "2027-01-15T11:25");
    await user.type(screen.getByRole("textbox", { name: "確認内容" }), "受付Bの監査");
    await user.click(screen.getByRole("button", { name: "処方監査を登録" }));

    await waitFor(() => {
      expect(posts).toHaveLength(1);
    });
    expect(posts[0]).toMatchObject({
      reception_ref: otherReceptionRef,
      confirmation_summary: "受付Bの監査",
    });
  });

  it("レビュー#2: 同時照会が片方だけの入力では送信せず入力を保持する", async () => {
    const user = userEvent.setup();
    const posts: Record<string, unknown>[] = [];
    mockAuditsPanelFetch(posts, []);
    render(auditsPanelElement(RECEPTION_REF));

    await user.type(await screen.findByLabelText("監査日時"), "2027-01-15T11:20");
    await user.type(screen.getByRole("textbox", { name: "確認内容" }), "監査確認済み");
    await user.type(screen.getByRole("textbox", { name: "同時照会内容" }), "疑義照会の内容");
    await user.click(screen.getByRole("button", { name: "処方監査を登録" }));

    expect(await screen.findByText(/同時照会日時と同時照会内容の両方/)).toBeVisible();
    expect(posts).toHaveLength(0);
    expect(screen.getByRole("textbox", { name: "確認内容" })).toHaveValue("監査確認済み");
    expect(screen.getByRole("textbox", { name: "同時照会内容" })).toHaveValue("疑義照会の内容");

    await user.type(screen.getByLabelText("同時照会日時"), "2027-01-15T10:40");
    await user.click(screen.getByRole("button", { name: "処方監査を登録" }));
    await waitFor(() => {
      expect(posts).toHaveLength(1);
    });
    expect(posts[0]?.inquiry).toMatchObject({ inquiry_content: "疑義照会の内容" });
  });

  it("レビュー#5: 表示件数は正の十進整数のみ受理し十進文字列のまま要求する", async () => {
    const user = userEvent.setup();
    const urls: string[] = [];
    mockAuditsPanelFetch([], urls);
    render(auditsPanelElement(RECEPTION_REF));
    await screen.findByRole("button", { name: "件数を適用" });
    const getCountBefore = urls.filter((url) => url.includes("page_size=")).length;

    const pageSizeInput = screen.getByLabelText("表示件数");
    await user.clear(pageSizeInput);
    await user.type(pageSizeInput, "10abc");
    await user.click(screen.getByRole("button", { name: "件数を適用" }));

    expect(await screen.findByText("表示件数は正の整数で入力してください。")).toBeVisible();
    expect(urls.filter((url) => url.includes("page_size=")).length).toBe(getCountBefore);

    await user.clear(pageSizeInput);
    await user.type(pageSizeInput, "999999999999999999999");
    await user.click(screen.getByRole("button", { name: "件数を適用" }));

    await waitFor(() => {
      expect(urls.some((url) => url.includes("page_size=999999999999999999999"))).toBe(true);
    });
  });

  it("レビュー#5再: 安全整数を超える表示件数でも応答page_size文字列を正確に反映する", async () => {
    const user = userEvent.setup();
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.includes("/prescription-audits")) {
        urls.push(url);
        const parsed = new URL(url, "http://localhost");
        const rawPageSize = parsed.searchParams.get("page_size") ?? "50";
        // モックは修正後契約を写す: 安全整数までは数値、超えると十進文字列で正確に返す。
        const pageSize: number | string =
          rawPageSize.length < 16 ||
          (rawPageSize.length === 16 && rawPageSize <= "9007199254740991")
            ? Number(rawPageSize)
            : rawPageSize;
        return Response.json({
          patient_ref: PATIENT_REF,
          items: [
            {
              id: "audit-huge-page-size",
              reception_ref: RECEPTION_REF,
              store_id: "store-a",
              store_name: "さくら本店",
              audited_at: "2027-01-15T10:30:00+09:00",
              interaction_status: "no_issue",
              duplication_status: "no_issue",
              contraindication_status: "no_issue",
              confirmation_summary: "巨大表示件数の監査記録",
              recorded_at: "2027-01-15T10:31:00+09:00",
              inquiries: [],
            },
          ],
          total_count: 1,
          page: 1,
          page_size: pageSize,
          has_next: false,
        });
      }
      return Response.json([]);
    });
    render(auditsPanelElement(RECEPTION_REF));
    expect(await screen.findByText("巨大表示件数の監査記録")).toBeVisible();

    const pageSizeInput = screen.getByLabelText("表示件数");
    await user.clear(pageSizeInput);
    await user.type(pageSizeInput, "9007199254740993");
    await user.click(screen.getByRole("button", { name: "件数を適用" }));

    await waitFor(() => {
      expect(urls.some((url) => url.includes("page_size=9007199254740993"))).toBe(true);
    });
    // 応答の page_size 文字列を Zod が受理し、履歴表示がエラーに置き換わらないこと。
    await waitFor(() => {
      expect(screen.getByText("巨大表示件数の監査記録")).toBeVisible();
    });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("レビュー指摘1: UTC等の非JSTタイムスタンプをJST暦日で表示する", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.includes("/prescription-audits")) {
        return Response.json({
          patient_ref: PATIENT_REF,
          items: [
            {
              id: "audit-utc",
              reception_ref: RECEPTION_REF,
              store_id: "store-a",
              store_name: "さくら本店",
              // UTC 2027-01-15T16:00:00Z は JST では 2027-01-16T01:00。
              audited_at: "2027-01-15T16:00:00+00:00",
              interaction_status: "no_issue",
              duplication_status: "no_issue",
              contraindication_status: "no_issue",
              confirmation_summary: "UTC監査の記録",
              recorded_at: "2027-01-15T16:05:00+00:00",
              inquiries: [],
            },
          ],
          total_count: 1,
          page: 1,
          page_size: 50,
          has_next: false,
        });
      }
      return Response.json([]);
    });
    render(auditsPanelElement(RECEPTION_REF));
    const table = await screen.findByRole("table", { name: "処方監査履歴" });
    expect(table.textContent).toContain("2027-01-16");
    expect(table.textContent).not.toContain("2027-01-15");
  });
});
