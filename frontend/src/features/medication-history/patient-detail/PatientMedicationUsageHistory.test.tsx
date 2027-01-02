import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AuthUser } from "@/features/auth/schemas";
import { TenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { AUTH_SESSION_CHANGED_KEY } from "@/features/auth/useAuth";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PatientDetailContainer } from "./PatientDetailContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/patients/pat_828000000001",
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const PATIENT_REF = "pat_828000000001";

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

function storeLandingResponse() {
  return Response.json({
    admin_tier: "store_user",
    is_corporation_admin: false,
    recommended_route: "/tenant/stores/store-a",
    empty_state_kind: "none",
    stores: [
      {
        id: "store-a",
        name: "さくら本店",
        access_mode: "full",
        permissions: ["medication_history_read"],
        business_status: "open",
        closed_store_view_enabled: false,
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
  return Response.json([
    { id: "prescription", name: "処方箋受付", custom: false, active: true },
    { id: "in_person", name: "来局相談", custom: false, active: true },
  ]);
}

function patientDetailResponse() {
  const latestEvent = {
    id: "event-latest",
    public_ref: "cev_828000000002",
    store_id: "store-b",
    store_name: "さくら支店",
    event_type_id: "prescription",
    event_type_name: "処方箋受付",
    occurred_at: "2027-01-15T11:00:00+09:00",
    version: 3,
    settings: {
      corporation_version: null,
      store_version: null,
      checklist: ["SOAP"],
      nsips_change_policy: "reopen",
    },
    draft: { SOAP: "最新の確定済み指導メモ" },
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
    dispensed_medications: [
      {
        brand_name: "アムロジピン錠5mg",
        generic_name: "",
        ingredient_name: "",
        drug_code: "",
        dosage: "朝食後",
        dose_per_time: "1錠",
        frequency_per_day: "1回",
        days: "30日",
        dispensed_quantity: "30",
      },
    ],
    clinical_profile_snapshot: null,
    effective_entries: { SOAP: "最新の確定済み指導メモ" },
    has_confirmed_revisions: false,
  };
  return Response.json({
    profile: {
      public_ref: PATIENT_REF,
      full_name: "山田 太郎",
      full_name_kana: "ヤマダ タロウ",
      birth_date: "1990-01-15",
      age: 37,
      sex: "male",
      last_visit_date: "2027-01-15",
      height_cm: "170.5",
      weight_kg: "65.2",
      address: "東京都千代田区1-1-1",
      phone: "03-1111-2222",
      allergies: ["ペニシリン"],
      adverse_reactions: [],
      concomitant_medications: [
        { brand_name: "現在頭書きのみの併用薬", generic_name: "", ingredient_name: "" },
      ],
      has_ongoing_precaution: false,
      version: 1,
    },
    latest_event_ref: latestEvent.public_ref,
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

function usageHistoryResponse({
  items,
  totalCount = items.length,
  page = 1,
  pageSize = 50,
  hasNext = false,
  summaries,
  includeForbiddenExtraFields = false,
}: {
  items: Array<{
    event_ref: string;
    recorded_date: string;
    occurred_at: string;
    store_id: string;
    store_name: string;
    event_type_name: string;
    category: "dispensed" | "concomitant" | "otc";
    source: "dispensed" | "profile_snapshot" | "note";
    medication_name: string;
    note_field_name?: string;
    dosage?: string;
    dose_per_time?: string;
    frequency_per_day?: string;
    days?: string;
  }>;
  totalCount?: number;
  page?: number;
  pageSize?: number;
  hasNext?: boolean;
  summaries?: Array<{
    medication_name: string;
    category: "dispensed" | "concomitant" | "otc";
    prescription_count: number;
    first_prescribed_date: string;
    last_prescribed_date: string;
  }>;
  includeForbiddenExtraFields?: boolean;
}) {
  return Response.json({
    patient_ref: PATIENT_REF,
    items: items.map((item) => ({
      note_field_name: "",
      dosage: "",
      dose_per_time: "",
      frequency_per_day: "",
      days: "",
      ...item,
    })),
    total_count: totalCount,
    page,
    page_size: pageSize,
    has_next: hasNext,
    ...(summaries ? { summaries } : {}),
    ...(includeForbiddenExtraFields
      ? {
          patient_id: "patient-secret-828",
          clinical_profile_number: "profile-secret-828",
          insurance_number: "insurance-secret-828",
          rececon_patient_id: "rececon-secret-828",
        }
      : {}),
  });
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  globalThis.localStorage.removeItem(AUTH_SESSION_CHANGED_KEY);
  window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}`);
});

describe("患者詳細フッター「使用薬剤履歴」（Issue #828）", () => {
  it("AC-01 / AC-02 / AC-06: フッターに使用薬剤履歴が表示され選択で3区分の履歴を表示し残る切り出し3機能は非表示・禁止識別子を露出しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const usageUrls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/medication-usage-history`)) {
        usageUrls.push(url);
        return usageHistoryResponse({
          includeForbiddenExtraFields: true,
          items: [
            {
              event_ref: "cev_828000000002",
              recorded_date: "2027-01-15",
              occurred_at: "2027-01-15T11:00:00+09:00",
              store_id: "store-b",
              store_name: "さくら支店",
              event_type_name: "処方箋受付",
              category: "dispensed",
              source: "dispensed",
              medication_name: "アムロジピン錠5mg",
              dosage: "朝食後",
              dose_per_time: "1錠",
              frequency_per_day: "1回",
              days: "30日",
            },
            {
              event_ref: "cev_828000000002",
              recorded_date: "2027-01-15",
              occurred_at: "2027-01-15T11:00:00+09:00",
              store_id: "store-b",
              store_name: "さくら支店",
              event_type_name: "処方箋受付",
              category: "concomitant",
              source: "profile_snapshot",
              medication_name: "ロキソニン錠60mg",
              dosage: "頓服",
              dose_per_time: "1錠",
              days: "継続",
            },
            {
              event_ref: "cev_828000000001",
              recorded_date: "2027-01-10",
              occurred_at: "2027-01-10T10:00:00+09:00",
              store_id: "store-a",
              store_name: "さくら本店",
              event_type_name: "来局相談",
              category: "otc",
              source: "note",
              medication_name: "バファリンA・胃腸薬を頓服使用\n備考: 昨日から",
              note_field_name: "市販薬",
            },
          ],
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    const { container } = renderPatientDetail();

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });

    // AC-01: フッターに「処方監査」が加わり、残る切り出し1機能は非表示のまま。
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
    for (const deferredFeature of ["残薬確認"]) {
      expect(screen.queryByRole("tab", { name: deferredFeature })).toBeNull();
      expect(screen.queryByText(deferredFeature)).toBeNull();
    }

    // AC-01: フッターから「使用薬剤履歴」を選ぶと中央カラムが切り替わり集約 API を呼ぶ。
    const usageTab = within(footerBar).getByRole("tab", { name: "使用薬剤履歴" });
    await user.click(usageTab);
    expect(usageTab).toHaveAttribute("aria-selected", "true");
    expect(within(centerRegion).getByRole("tabpanel")).toHaveAttribute(
      "aria-labelledby",
      "patient-detail-tab-medication_usage_history",
    );

    const historyTable = await within(centerRegion).findByRole("table", {
      name: "使用薬剤履歴",
    });
    await waitFor(() => {
      expect(usageUrls).toHaveLength(1);
    });
    expect(usageUrls[0]).toContain(
      `/api/tenant/medication-history/stores/store-a/patients/${PATIENT_REF}/medication-usage-history`,
    );

    // AC-02: 薬剤1項目につき1行、区分・薬剤名/全文・構造化用量用法期間・記録日・店舗名を表示する。
    const bodyRows = within(historyTable).getAllByRole("row").slice(1);
    expect(bodyRows).toHaveLength(3);
    expect(bodyRows[0]?.textContent).toContain("2027-01-15");
    expect(bodyRows[0]?.textContent).toContain("調剤薬");
    expect(bodyRows[0]?.textContent).toContain("アムロジピン錠5mg");
    expect(bodyRows[0]?.textContent).toContain("朝食後");
    expect(bodyRows[0]?.textContent).toContain("1錠");
    expect(bodyRows[0]?.textContent).toContain("30日");
    expect(bodyRows[0]?.textContent).toContain("さくら支店");

    expect(bodyRows[1]?.textContent).toContain("2027-01-15");
    expect(bodyRows[1]?.textContent).toContain("併用薬");
    expect(bodyRows[1]?.textContent).toContain("ロキソニン錠60mg");
    expect(bodyRows[1]?.textContent).toContain("頓服");
    expect(bodyRows[1]?.textContent).toContain("継続");

    expect(bodyRows[2]?.textContent).toContain("2027-01-10");
    expect(bodyRows[2]?.textContent).toContain("OTC");
    expect(bodyRows[2]?.textContent).toContain("バファリンA・胃腸薬を頓服使用");
    expect(bodyRows[2]?.textContent).toContain("備考: 昨日から");
    expect(bodyRows[2]?.textContent).toContain("さくら本店");

    // 現在の頭書き値は使用薬剤履歴テーブルに含まれない。
    expect(historyTable.textContent).not.toContain("現在頭書きのみの併用薬");

    // AC-06: 禁止識別子や書込操作 UI を画面・URL に露出しない（閲覧専用）。
    expect(container.innerHTML).not.toMatch(/(?:patient|profile|insurance|rececon)-secret-828/);
    expect(window.location.href).not.toContain("patient-secret-828");
    expect(within(centerRegion).queryByRole("button", { name: "下書きを保存" })).toBeNull();
    expect(within(centerRegion).queryByRole("button", { name: "確定を実行" })).toBeNull();

    // 既存タブへ戻して切替が壊れていないことを確認する。
    await user.click(within(footerBar).getByRole("tab", { name: "タイムライン" }));
    expect(within(centerRegion).getByRole("heading", { name: "タイムライン" })).toBeVisible();
  });

  it("AC-05 / INV-E5: 50件超の履歴で総件数を表示し次ページ・前ページ移動ができる", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const requestedPages: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/medication-usage-history`)) {
        const parsed = new URL(url, "http://localhost");
        const pageParam = parsed.searchParams.get("page") ?? "1";
        requestedPages.push(pageParam);
        if (pageParam === "2") {
          return usageHistoryResponse({
            totalCount: 52,
            page: 2,
            pageSize: 50,
            hasNext: false,
            items: [
              {
                event_ref: "cev_828000000099",
                recorded_date: "2027-01-01",
                occurred_at: "2027-01-01T10:00:00+09:00",
                store_id: "store-a",
                store_name: "さくら本店",
                event_type_name: "処方箋受付",
                category: "dispensed",
                source: "dispensed",
                medication_name: "2ページ目薬剤B",
              },
            ],
          });
        }
        return usageHistoryResponse({
          totalCount: 52,
          page: 1,
          pageSize: 50,
          hasNext: true,
          items: [
            {
              event_ref: "cev_828000000001",
              recorded_date: "2027-01-15",
              occurred_at: "2027-01-15T10:00:00+09:00",
              store_id: "store-a",
              store_name: "さくら本店",
              event_type_name: "処方箋受付",
              category: "dispensed",
              source: "dispensed",
              medication_name: "1ページ目薬剤A",
            },
          ],
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "使用薬剤履歴" }));

    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    expect(await within(centerRegion).findByText("1ページ目薬剤A")).toBeVisible();
    expect(within(centerRegion).getByText(/52件/)).toBeVisible();
    expect(within(centerRegion).queryByRole("button", { name: "前のページへ" })).toBeNull();

    await user.click(within(centerRegion).getByRole("button", { name: "次のページへ" }));
    expect(await within(centerRegion).findByText("2ページ目薬剤B")).toBeVisible();
    expect(within(centerRegion).queryByRole("button", { name: "次のページへ" })).toBeNull();

    await user.click(within(centerRegion).getByRole("button", { name: "前のページへ" }));
    expect(await within(centerRegion).findByText("1ページ目薬剤A")).toBeVisible();
    expect(requestedPages).toContain("2");
  });

  it("AC-01: 使用薬剤履歴が0件の場合は空状態メッセージを表示し表を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/medication-usage-history`)) {
        return usageHistoryResponse({ items: [], totalCount: 0, page: 1, hasNext: false });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "使用薬剤履歴" }));

    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    expect(
      await within(centerRegion).findByText(/使用薬剤履歴.*ありません|履歴はありません/),
    ).toBeVisible();
    expect(within(centerRegion).queryByRole("table", { name: "使用薬剤履歴" })).toBeNull();
  });

  it("AC-01: 使用薬剤履歴の取得に失敗した場合はエラー表示し表を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/medication-usage-history`)) {
        throw new Error("network failure");
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "使用薬剤履歴" }));

    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    expect(await within(centerRegion).findByRole("alert")).toBeVisible();
    expect(within(centerRegion).getByRole("button", { name: "再試行" })).toBeVisible();
    expect(within(centerRegion).queryByRole("table", { name: "使用薬剤履歴" })).toBeNull();
  });

  it("別タブのアカウント切替後は旧職員の履歴を隠して新職員の履歴を読み直す", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const secondHistory = Promise.withResolvers<Response>();
    let historyCalls = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/medication-usage-history`)) {
        historyCalls += 1;
        if (historyCalls > 1) return secondHistory.promise;
        return usageHistoryResponse({
          items: [
            {
              event_ref: `cev_00000000000${historyCalls}`,
              recorded_date: "2027-01-15",
              occurred_at: "2027-01-15T10:00:00+09:00",
              store_id: "store-a",
              store_name: "さくら薬局",
              event_type_name: "処方箋受付",
              category: "dispensed",
              source: "dispensed",
              medication_name: historyCalls === 1 ? "旧職員の履歴" : "新職員の履歴",
            },
          ],
          totalCount: 1,
          page: 1,
          hasNext: false,
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "使用薬剤履歴" }));
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    expect(await within(centerRegion).findByText("旧職員の履歴")).toBeVisible();

    window.dispatchEvent(
      new StorageEvent("storage", {
        key: AUTH_SESSION_CHANGED_KEY,
        oldValue: "session-1",
        newValue: "session-2",
      }),
    );
    expect(within(centerRegion).queryByText("旧職員の履歴")).toBeNull();
    expect(await within(centerRegion).findByRole("status")).toBeVisible();
    secondHistory.resolve(
      usageHistoryResponse({
        items: [
          {
            event_ref: "cev_000000000002",
            recorded_date: "2027-01-16",
            occurred_at: "2027-01-16T10:00:00+09:00",
            store_id: "store-a",
            store_name: "さくら薬局",
            event_type_name: "処方箋受付",
            category: "dispensed",
            source: "dispensed",
            medication_name: "新職員の履歴",
          },
        ],
        totalCount: 1,
        page: 1,
        hasNext: false,
      }),
    );
    expect(await within(centerRegion).findByText("新職員の履歴")).toBeVisible();
  });

  it("ページ2の取得失敗時も前ページへ戻れて再試行できる", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    let pageTwoAttempts = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/medication-usage-history`)) {
        const parsed = new URL(url, window.location.origin);
        if (parsed.searchParams.get("page") === "2") {
          pageTwoAttempts += 1;
          if (pageTwoAttempts === 1) throw new Error("temporary network failure");
          return usageHistoryResponse({
            items: [],
            totalCount: 0,
            page: 2,
            hasNext: false,
          });
        }
        return usageHistoryResponse({
          items: [
            {
              event_ref: "cev_000000000001",
              recorded_date: "2027-01-15",
              occurred_at: "2027-01-15T10:00:00+09:00",
              store_id: "store-a",
              store_name: "さくら薬局",
              event_type_name: "処方箋受付",
              category: "dispensed",
              source: "dispensed",
              medication_name: "1ページ目薬剤",
            },
          ],
          totalCount: 51,
          page: 1,
          hasNext: true,
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "使用薬剤履歴" }));
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(await within(centerRegion).findByRole("button", { name: "次のページへ" }));
    expect(await within(centerRegion).findByRole("alert")).toBeVisible();
    expect(within(centerRegion).getByRole("button", { name: "前のページへ" })).toBeVisible();
    await user.click(within(centerRegion).getByRole("button", { name: "再試行" }));
    expect(await within(centerRegion).findByText("使用薬剤履歴はありません。")).toBeVisible();
    await user.click(within(centerRegion).getByRole("button", { name: "前のページへ" }));
    expect(await within(centerRegion).findByText("1ページ目薬剤")).toBeVisible();
  });

  it("薬品別サマリーに処方回数・初回処方日・最終処方日を表示する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/medication-usage-history`)) {
        return usageHistoryResponse({
          summaries: [
            {
              medication_name: "アムロジピン錠5mg",
              category: "dispensed",
              prescription_count: 3,
              first_prescribed_date: "2027-01-05",
              last_prescribed_date: "2027-01-20",
            },
          ],
          items: [
            {
              event_ref: "cev_828000000010",
              recorded_date: "2027-01-20",
              occurred_at: "2027-01-20T10:00:00+09:00",
              store_id: "store-a",
              store_name: "さくら本店",
              event_type_name: "処方箋受付",
              category: "dispensed",
              source: "dispensed",
              medication_name: "アムロジピン錠5mg",
              days: "30日",
            },
          ],
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "使用薬剤履歴" }));
    const summaryTable = await screen.findByRole("table", { name: "薬品別サマリー" });
    expect(within(summaryTable).getByText("アムロジピン錠5mg")).toBeVisible();
    expect(within(summaryTable).getByText("3回")).toBeVisible();
    expect(within(summaryTable).getByText("2027-01-05")).toBeVisible();
    expect(within(summaryTable).getByText("2027-01-20")).toBeVisible();
  });
});
