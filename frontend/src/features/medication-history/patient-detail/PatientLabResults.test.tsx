import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AuthUser } from "@/features/auth/schemas";
import { TenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PatientDetailContainer } from "./PatientDetailContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/patients/pat_829000000001",
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const PATIENT_REF = "pat_829000000001";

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
      lab_items: [{ name: "AST", unit: "U/L", low: "10", high: "40" }],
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
    public_ref: "cev_829000000002",
    store_id: "store-a",
    store_name: "さくら本店",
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
    dispensed_medications: [],
    clinical_profile_snapshot: null,
    effective_entries: { SOAP: "最新の確定済み指導メモ" },
    has_confirmed_revisions: false,
  };
  return Response.json({
    profile: {
      public_ref: PATIENT_REF,
      full_name: "検査 太郎",
      full_name_kana: "ケンサ タロウ",
      birth_date: "1990-01-15",
      age: 37,
      sex: "male",
      last_visit_date: "2027-01-15",
      height_cm: "170.5",
      weight_kg: "65.2",
      address: "東京都千代田区1-1-1",
      phone: "03-1111-2222",
      allergies: [],
      adverse_reactions: [],
      concomitant_medications: [],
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

type LabRowFixture = {
  id: string;
  series_id: string;
  revision: number;
  store_id: string;
  store_name: string;
  item_name: string;
  lab_item_name: string | null;
  measured_value: string;
  unit: string;
  measured_on: string;
  source: string;
  correction_reason: string | null;
  created_at: string;
  recorded_at: string;
};

function labResultsResponse({
  items,
  totalCount = items.length,
  page = 1,
  pageSize = 50,
  hasNext = false,
}: {
  items: LabRowFixture[];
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
});

describe("患者詳細フッター「検査値（LabResult）」（Issue #829）", () => {
  it("AC-01 / AC-02 / AC-06: フッターに検査値が加わり時系列一覧と初期項目・汎用名称登録ができ禁止識別子を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const postedBodies: Record<string, unknown>[] = [];
    let rows: LabRowFixture[] = [
      {
        id: "lab-1",
        series_id: "lab-1",
        revision: 1,
        store_id: "store-a",
        store_name: "さくら本店",
        item_name: "eGFR",
        lab_item_name: null,
        measured_value: "58.2",
        unit: "mL/min/1.73m2",
        measured_on: "2027-01-15",
        source: "検査結果用紙",
        correction_reason: null,
        created_at: "2027-01-15T01:00:00Z",
        recorded_at: "2027-01-15T01:00:00Z",
      },
      {
        id: "lab-2",
        series_id: "lab-2",
        revision: 1,
        store_id: "store-b",
        store_name: "さくら支店",
        item_name: "HbA1c",
        lab_item_name: null,
        measured_value: "6.8",
        unit: "%",
        measured_on: "2027-01-10",
        source: "お薬手帳",
        correction_reason: null,
        created_at: "2027-01-10T01:00:00Z",
        recorded_at: "2027-01-10T01:00:00Z",
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`) && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        postedBodies.push(body);
        const created: LabRowFixture = {
          id: "lab-3",
          series_id: "lab-3",
          revision: 1,
          store_id: "store-a",
          store_name: "さくら本店",
          item_name: String(body.item_name),
          lab_item_name: (body.lab_item_name as string | null) ?? null,
          measured_value: String(body.measured_value),
          unit: String(body.unit),
          measured_on: String(body.measured_on),
          source: String(body.source),
          correction_reason: null,
          created_at: "2027-01-15T02:00:00Z",
          recorded_at: "2027-01-15T02:00:00Z",
        };
        const firstRow = rows[0];
        const secondRow = rows[1];
        rows = [...(firstRow ? [firstRow] : []), created, ...(secondRow ? [secondRow] : [])];
        return Response.json(created, { status: 201 });
      }
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`)) {
        return labResultsResponse({ items: rows });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    const { container } = renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });

    // フッターに7項目が表示され、残る切り出し1機能（残薬確認）は非表示のまま。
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
    }

    await user.click(within(footerBar).getByRole("tab", { name: "検査値" }));

    // 一覧テーブルに項目・数値・単位・検査日・出典・記録元店舗名が表示される。
    const labTable = await within(centerRegion).findByRole("table", { name: "検査値" });
    const bodyRows = within(labTable).getAllByRole("row").slice(1);
    expect(bodyRows).toHaveLength(2);
    expect(bodyRows[0]?.textContent).toContain("2027-01-15");
    expect(bodyRows[0]?.textContent).toContain("eGFR");
    expect(bodyRows[0]?.textContent).toContain("58.2");
    expect(bodyRows[0]?.textContent).toContain("mL/min/1.73m2");
    expect(bodyRows[0]?.textContent).toContain("検査結果用紙");
    expect(bodyRows[0]?.textContent).toContain("さくら本店");
    // 他店舗行（store-b）には訂正ボタンを表示しない。
    const firstBodyRow = bodyRows[0];
    const secondBodyRow = bodyRows[1];
    expect(firstBodyRow).toBeDefined();
    expect(secondBodyRow).toBeDefined();
    if (!firstBodyRow || !secondBodyRow) throw new Error("行が見つかりません。");
    expect(within(firstBodyRow).getByRole("button", { name: "訂正" })).toBeVisible();
    expect(within(secondBodyRow).queryByRole("button", { name: "訂正" })).toBeNull();

    // 初期項目（eGFR・Cr・HbA1c）の選択候補が表示される。
    expect(within(centerRegion).getByRole("button", { name: "eGFR" })).toBeVisible();
    expect(within(centerRegion).getByRole("button", { name: "Cr" })).toBeVisible();
    expect(within(centerRegion).getByRole("button", { name: "HbA1c" })).toBeVisible();

    // 汎用名称の検査項目を自由入力で登録できる。
    await user.type(within(centerRegion).getByRole("textbox", { name: "検査項目" }), "フェリチン");
    await user.type(within(centerRegion).getByRole("textbox", { name: "測定値" }), "85.5");
    await user.type(within(centerRegion).getByRole("textbox", { name: "単位" }), "ng/mL");
    const dateInput = within(centerRegion).getByLabelText("検査日");
    await user.clear(dateInput);
    await user.type(dateInput, "2027-01-15");
    await user.type(within(centerRegion).getByRole("textbox", { name: "出典" }), "他院紹介状");
    await user.click(within(centerRegion).getByRole("button", { name: "検査値を登録" }));

    await waitFor(() => expect(postedBodies).toHaveLength(1));
    expect(postedBodies[0]).toEqual({
      item_name: "フェリチン",
      lab_item_name: null,
      measured_value: "85.5",
      unit: "ng/mL",
      measured_on: "2027-01-15",
      source: "他院紹介状",
    });
    expect(await within(centerRegion).findByText("フェリチン")).toBeVisible();

    // AC-06: 禁止識別子ラベルを画面・URLへ露出しない。
    for (const forbiddenLabel of ["内部患者ID", "レセコン患者番号", "頭書き番号", "保険記号番号"]) {
      expect(container.textContent).not.toContain(forbiddenLabel);
    }
    expect(window.location.href).not.toContain("patient_id=");
  });

  it("AC-01: 閲覧専用店舗では検査値を閲覧できるが登録フォームと訂正ボタンを表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse({ readOnly: true });
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`)) {
        return labResultsResponse({
          items: [
            {
              id: "lab-ro-1",
              series_id: "lab-ro-1",
              revision: 1,
              store_id: "store-a",
              store_name: "さくら本店",
              item_name: "Cr",
              lab_item_name: null,
              measured_value: "0.92",
              unit: "mg/dL",
              measured_on: "2027-01-15",
              source: "検査結果用紙",
              correction_reason: null,
              created_at: "2027-01-15T01:00:00Z",
              recorded_at: "2027-01-15T01:00:00Z",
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
    await user.click(within(footerBar).getByRole("tab", { name: "検査値" }));

    const labTable = await within(centerRegion).findByRole("table", { name: "検査値" });
    expect(labTable.textContent).toContain("Cr");
    expect(labTable.textContent).toContain("0.92");
    expect(within(centerRegion).queryByRole("button", { name: "検査値を登録" })).toBeNull();
    expect(within(centerRegion).queryByRole("button", { name: "訂正" })).toBeNull();
  });

  it("AC-03: 追記型訂正ダイアログで訂正後の有効値だけを表示し、未来日422エラーを案内する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const correctionBodies: Record<string, unknown>[] = [];
    let rows: LabRowFixture[] = [
      {
        id: "lab-1",
        series_id: "lab-1",
        revision: 1,
        store_id: "store-a",
        store_name: "さくら本店",
        item_name: "eGFR",
        lab_item_name: null,
        measured_value: "58.2",
        unit: "mL/min/1.73m2",
        measured_on: "2027-01-15",
        source: "検査結果用紙",
        correction_reason: null,
        created_at: "2027-01-15T01:00:00Z",
        recorded_at: "2027-01-15T01:00:00Z",
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes("/lab-results/lab-1/corrections") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        correctionBodies.push(body);
        const current = rows[0];
        if (!current) throw new Error("訂正対象行がありません。");
        const updated: LabRowFixture = {
          ...current,
          id: "lab-1-rev2",
          revision: 2,
          measured_value: String(body.measured_value),
          correction_reason: String(body.reason),
          recorded_at: "2027-01-15T03:00:00Z",
        };
        rows = [updated];
        return Response.json(updated, { status: 201 });
      }
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`) && init?.method === "POST") {
        return Response.json(
          {
            code: "FUTURE_DATE_NOT_ALLOWED",
            detail: "未来日の検査値は登録できません。",
          },
          { status: 422 },
        );
      }
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`)) {
        return labResultsResponse({ items: rows });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "検査値" }));

    await within(centerRegion).findByRole("table", { name: "検査値" });

    // 未来日登録で API 422 エラーが表示される。
    await user.type(within(centerRegion).getByRole("textbox", { name: "検査項目" }), "Cr");
    await user.type(within(centerRegion).getByRole("textbox", { name: "測定値" }), "1.0");
    await user.type(within(centerRegion).getByRole("textbox", { name: "単位" }), "mg/dL");
    const dateInput = within(centerRegion).getByLabelText("検査日");
    await user.clear(dateInput);
    await user.type(dateInput, "2027-01-16");
    await user.type(within(centerRegion).getByRole("textbox", { name: "出典" }), "検査結果用紙");
    await user.click(within(centerRegion).getByRole("button", { name: "検査値を登録" }));
    expect(await within(centerRegion).findByRole("alert")).toHaveTextContent(
      "未来日の検査値は登録できません。",
    );

    // 追記型訂正ダイアログで訂正し、有効値のみが表示される。
    await user.click(within(centerRegion).getByRole("button", { name: "訂正" }));
    const dialog = await screen.findByRole("dialog", { name: "検査値を訂正" });
    const valueField = within(dialog).getByRole("textbox", { name: "測定値" });
    await user.clear(valueField);
    await user.type(valueField, "61.4");
    await user.type(within(dialog).getByRole("textbox", { name: "訂正理由" }), "転記誤りの訂正");
    await user.click(within(dialog).getByRole("button", { name: "訂正を保存" }));

    await waitFor(() => expect(correctionBodies).toHaveLength(1));
    expect(correctionBodies[0]).toMatchObject({
      expected_revision: 1,
      measured_value: "61.4",
      reason: "転記誤りの訂正",
    });
    const table = await within(centerRegion).findByRole("table", { name: "検査値" });
    expect(table.textContent).toContain("61.4");
    expect(table.textContent).not.toContain("58.2");
  });

  it("AC-05: 50件上限のページングと前後ページ移動および0件・失敗時の表示を行う", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const requestedPages: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`)) {
        const parsed = new URL(url, "http://localhost");
        const page = Number(parsed.searchParams.get("page") ?? "1");
        requestedPages.push(`${page}:${parsed.searchParams.get("page_size") ?? ""}`);
        if (page === 1) {
          return labResultsResponse({
            items: Array.from({ length: 50 }, (_, idx) => ({
              id: `lab-p1-${idx}`,
              series_id: `lab-p1-${idx}`,
              revision: 1,
              store_id: "store-a",
              store_name: "さくら本店",
              item_name: `項目${idx + 1}`,
              lab_item_name: null,
              measured_value: `${idx + 1}`,
              unit: "U/L",
              measured_on: "2027-01-15",
              source: "検査結果用紙",
              correction_reason: null,
              created_at: "2027-01-15T01:00:00Z",
              recorded_at: "2027-01-15T01:00:00Z",
            })),
            totalCount: 51,
            page: 1,
            pageSize: 50,
            hasNext: true,
          });
        }
        return labResultsResponse({
          items: [
            {
              id: "lab-p2-0",
              series_id: "lab-p2-0",
              revision: 1,
              store_id: "store-a",
              store_name: "さくら本店",
              item_name: "項目51",
              lab_item_name: null,
              measured_value: "51",
              unit: "U/L",
              measured_on: "2027-01-10",
              source: "検査結果用紙",
              correction_reason: null,
              created_at: "2027-01-10T01:00:00Z",
              recorded_at: "2027-01-10T01:00:00Z",
            },
          ],
          totalCount: 51,
          page: 2,
          pageSize: 50,
          hasNext: false,
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "検査値" }));

    expect(await within(centerRegion).findByText("全51件中 50件を表示しています。")).toBeVisible();
    await user.click(within(centerRegion).getByRole("button", { name: "次のページへ" }));
    expect(await within(centerRegion).findByText("全51件中 1件を表示しています。")).toBeVisible();
    expect(within(centerRegion).getByText("項目51")).toBeVisible();
    expect(requestedPages).toEqual(["1:50", "2:50"]);

    await user.click(within(centerRegion).getByRole("button", { name: "前のページへ" }));
    expect(await within(centerRegion).findByText("全51件中 50件を表示しています。")).toBeVisible();
  });

  it("AC-05: 0件の場合は空表示を行いテーブルを表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`)) {
        return labResultsResponse({ items: [], totalCount: 0 });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "検査値" }));

    expect(await within(centerRegion).findByText("検査値は登録されていません。")).toBeVisible();
    expect(within(centerRegion).queryByRole("table", { name: "検査値" })).toBeNull();
    expect(within(centerRegion).queryByRole("button", { name: "次のページへ" })).toBeNull();
  });

  it("AC-05: 取得失敗時はエラー表示と再試行ボタンを行いテーブルを表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`)) {
        return Response.json(
          { error: { code: "INTERNAL_ERROR", message: "検査値の取得に失敗しました。" } },
          { status: 500 },
        );
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "検査値" }));

    const alert = await within(centerRegion).findByRole("alert");
    expect(alert).toBeVisible();
    expect(alert).toHaveTextContent("HTTP 500");
    expect(within(centerRegion).getByRole("button", { name: "再試行" })).toBeVisible();
    expect(within(centerRegion).queryByRole("table", { name: "検査値" })).toBeNull();
  });

  it("AC-02 / AC-03: 訂正ダイアログで店舗マスタ紐付けを解除して訂正できる", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const correctionBodies: Record<string, unknown>[] = [];
    let rows: LabRowFixture[] = [
      {
        id: "lab-linked-1",
        series_id: "lab-linked-1",
        revision: 1,
        store_id: "store-a",
        store_name: "さくら本店",
        item_name: "AST",
        lab_item_name: "旧マスタ項目",
        measured_value: "24",
        unit: "U/L",
        measured_on: "2027-01-15",
        source: "検査結果用紙",
        correction_reason: null,
        created_at: "2027-01-15T01:00:00Z",
        recorded_at: "2027-01-15T01:00:00Z",
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes("/lab-results/lab-linked-1/corrections") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        correctionBodies.push(body);
        const current = rows[0];
        if (!current) throw new Error("訂正対象行がありません。");
        const updated: LabRowFixture = {
          ...current,
          id: "lab-linked-1-rev2",
          revision: 2,
          lab_item_name: (body.lab_item_name as string | null) ?? null,
          measured_value: String(body.measured_value),
          correction_reason: String(body.reason),
          recorded_at: "2027-01-15T03:00:00Z",
        };
        rows = [updated];
        return Response.json(updated, { status: 201 });
      }
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`)) {
        return labResultsResponse({ items: rows });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "検査値" }));

    await within(centerRegion).findByRole("table", { name: "検査値" });
    await user.click(within(centerRegion).getByRole("button", { name: "訂正" }));
    const dialog = await screen.findByRole("dialog", { name: "検査値を訂正" });

    // 保存済みの旧紐付けが初期表示され、空欄化で解除（null送信）できる。
    const linkField = within(dialog).getByRole("textbox", { name: "店舗マスタ紐付け" });
    expect(linkField).toHaveValue("旧マスタ項目");
    await user.clear(linkField);
    const valueField = within(dialog).getByRole("textbox", { name: "測定値" });
    await user.clear(valueField);
    await user.type(valueField, "25");
    await user.type(
      within(dialog).getByRole("textbox", { name: "訂正理由" }),
      "紐付け解除を含む訂正",
    );
    await user.click(within(dialog).getByRole("button", { name: "訂正を保存" }));

    await waitFor(() => expect(correctionBodies).toHaveLength(1));
    expect(correctionBodies[0]).toMatchObject({
      expected_revision: 1,
      lab_item_name: null,
      measured_value: "25",
    });
    const table = await within(centerRegion).findByRole("table", { name: "検査値" });
    expect(table.textContent).toContain("25");
  });

  it("登録・訂正の送信中は全フィールドと項目選択を無効化し送信後の編集で入力を破棄しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    let releaseRegistration: (() => void) | null = null;
    let releaseCorrection: (() => void) | null = null;
    let rows: LabRowFixture[] = [
      {
        id: "lab-1",
        series_id: "lab-1",
        revision: 1,
        store_id: "store-a",
        store_name: "さくら本店",
        item_name: "eGFR",
        lab_item_name: null,
        measured_value: "58.2",
        unit: "mL/min/1.73m2",
        measured_on: "2027-01-15",
        source: "検査結果用紙",
        correction_reason: null,
        created_at: "2027-01-15T01:00:00Z",
        recorded_at: "2027-01-15T01:00:00Z",
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes("/lab-results/lab-1/corrections") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        const current = rows[0];
        if (!current) throw new Error("訂正対象行がありません。");
        const updated: LabRowFixture = {
          ...current,
          id: "lab-1-rev2",
          revision: 2,
          measured_value: String(body.measured_value),
          correction_reason: String(body.reason),
          recorded_at: "2027-01-15T03:00:00Z",
        };
        rows = rows.map((row) => (row.series_id === "lab-1" ? updated : row));
        return new Promise<Response>((resolve) => {
          releaseCorrection = () => resolve(Response.json(updated, { status: 201 }));
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`) && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        const created: LabRowFixture = {
          id: "lab-3",
          series_id: "lab-3",
          revision: 1,
          store_id: "store-a",
          store_name: "さくら本店",
          item_name: String(body.item_name),
          lab_item_name: (body.lab_item_name as string | null) ?? null,
          measured_value: String(body.measured_value),
          unit: String(body.unit),
          measured_on: String(body.measured_on),
          source: String(body.source),
          correction_reason: null,
          created_at: "2027-01-15T02:00:00Z",
          recorded_at: "2027-01-15T02:00:00Z",
        };
        const firstRow = rows[0];
        rows = [...(firstRow ? [firstRow] : []), created];
        return new Promise<Response>((resolve) => {
          releaseRegistration = () => resolve(Response.json(created, { status: 201 }));
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`)) {
        return labResultsResponse({ items: rows });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "検査値" }));
    await within(centerRegion).findByRole("table", { name: "検査値" });

    // 登録フォームを入力して送信し、サーバー応答を保留する。
    const itemField = within(centerRegion).getByRole("textbox", { name: "検査項目" });
    const valueField = within(centerRegion).getByRole("textbox", { name: "測定値" });
    const unitField = within(centerRegion).getByRole("textbox", { name: "単位" });
    const sourceField = within(centerRegion).getByRole("textbox", { name: "出典" });
    const dateField = within(centerRegion).getByLabelText("検査日");
    await user.type(itemField, "フェリチン");
    await user.type(valueField, "85.5");
    await user.type(unitField, "ng/mL");
    await user.clear(dateField);
    await user.type(dateField, "2027-01-15");
    await user.type(sourceField, "他院紹介状");
    await user.click(within(centerRegion).getByRole("button", { name: "検査値を登録" }));

    await waitFor(() => {
      expect(within(centerRegion).getByRole("button", { name: "検査値を登録" })).toBeDisabled();
    });
    // 送信中は全フィールドと初期項目・マスタ項目の選択ボタンを無効化する。
    expect(itemField).toBeDisabled();
    expect(valueField).toBeDisabled();
    expect(unitField).toBeDisabled();
    expect(dateField).toBeDisabled();
    expect(sourceField).toBeDisabled();
    for (const choice of ["eGFR", "Cr", "HbA1c", "AST"]) {
      expect(within(centerRegion).getByRole("button", { name: choice })).toBeDisabled();
    }
    // 送信後の編集試行で値が変わらないこと（成功時のリセットで黙って破棄される入力を作らない）。
    await user.click(within(centerRegion).getByRole("button", { name: "eGFR" }));
    expect(itemField).toHaveValue("フェリチン");
    expect(unitField).toHaveValue("ng/mL");
    // 無効化中は型入力が拒否される（実装により例外となる場合があるため捕捉し、値不変で反証する）。
    await user.type(valueField, "9").catch(() => undefined);
    expect(valueField).toHaveValue("85.5");

    await act(async () => {
      releaseRegistration?.();
    });
    // 成功後はフォームがリセットされ再び編集できる。
    await waitFor(() => {
      expect(valueField).toHaveValue("");
      expect(valueField).toBeEnabled();
    });
    await within(centerRegion).findByText("フェリチン");

    // 訂正ダイアログも送信中は全フィールドとキャンセルを無効化する。
    const correctionButton = within(centerRegion).getAllByRole("button", { name: "訂正" })[0];
    if (!correctionButton) throw new Error("訂正ボタンが見つかりません。");
    await user.click(correctionButton);
    const dialog = await screen.findByRole("dialog", { name: "検査値を訂正" });
    const dialogValueField = within(dialog).getByRole("textbox", { name: "測定値" });
    await user.clear(dialogValueField);
    await user.type(dialogValueField, "61.4");
    await user.type(within(dialog).getByRole("textbox", { name: "訂正理由" }), "転記誤りの訂正");
    await user.click(within(dialog).getByRole("button", { name: "訂正を保存" }));

    await waitFor(() => {
      expect(within(dialog).getByRole("button", { name: "訂正を保存" })).toBeDisabled();
    });
    expect(within(dialog).getByRole("textbox", { name: "検査項目" })).toBeDisabled();
    expect(within(dialog).getByRole("textbox", { name: "店舗マスタ紐付け" })).toBeDisabled();
    expect(dialogValueField).toBeDisabled();
    expect(within(dialog).getByRole("textbox", { name: "単位" })).toBeDisabled();
    expect(within(dialog).getByLabelText("検査日")).toBeDisabled();
    expect(within(dialog).getByRole("textbox", { name: "出典" })).toBeDisabled();
    expect(within(dialog).getByRole("textbox", { name: "訂正理由" })).toBeDisabled();
    const cancelButton = within(dialog).getByRole("button", { name: "キャンセル" });
    expect(cancelButton).toBeDisabled();
    // 送信中のキャンセル試行ではダイアログが閉じず、送信後の編集も受け付けない。
    await user.click(cancelButton);
    expect(screen.getByRole("dialog", { name: "検査値を訂正" })).toBeInTheDocument();
    await user.type(dialogValueField, "9").catch(() => undefined);
    expect(dialogValueField).toHaveValue("61.4");

    await act(async () => {
      releaseCorrection?.();
    });
    const table = await within(centerRegion).findByRole("table", { name: "検査値" });
    expect(table.textContent).toContain("61.4");
    expect(table.textContent).not.toContain("58.2");
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "検査値を訂正" })).toBeNull();
    });
  });

  it("detail の無い422はエラーコードで未来日かどうかを判別して表示する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    // POST のたびに返す検証エラー。detail を含めず errorCode だけで判別させる。
    let errorKind: "future" | "validation" = "future";

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`) && init?.method === "POST") {
        if (errorKind === "future") {
          return Response.json({ code: "FUTURE_DATE_NOT_ALLOWED" }, { status: 422 });
        }
        return Response.json(
          {
            code: "VALIDATION_ERROR",
            errors: [
              {
                loc: ["body", "measured_value"],
                msg: "必須項目が入力されていません。",
                type: "missing",
              },
            ],
          },
          { status: 422 },
        );
      }
      if (url.includes(`/patients/${PATIENT_REF}/lab-results`)) {
        return labResultsResponse({ items: [], totalCount: 0 });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    renderPatientDetail();
    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "検査値" }));
    await within(centerRegion).findByText("検査値は登録されていません。");

    await user.type(within(centerRegion).getByRole("textbox", { name: "検査項目" }), "Cr");
    await user.type(within(centerRegion).getByRole("textbox", { name: "測定値" }), "1.0");
    await user.type(within(centerRegion).getByRole("textbox", { name: "単位" }), "mg/dL");
    const dateInput = within(centerRegion).getByLabelText("検査日");
    await user.clear(dateInput);
    await user.type(dateInput, "2027-01-16");
    await user.type(within(centerRegion).getByRole("textbox", { name: "出典" }), "検査結果用紙");

    // 未来日422（FUTURE_DATE_NOT_ALLOWED）は未来日文言を表示する。
    await user.click(within(centerRegion).getByRole("button", { name: "検査値を登録" }));
    const futureAlert = await within(centerRegion).findByRole("alert");
    expect(futureAlert).toHaveTextContent("未来日の検査値は登録できません。");
    expect(futureAlert.textContent).not.toContain("入力内容を確認してください。");

    // 非未来日422（VALIDATION_ERROR）は未来日文言ではなく入力確認の汎用文言を表示する。
    errorKind = "validation";
    await user.click(within(centerRegion).getByRole("button", { name: "検査値を登録" }));
    await waitFor(() => {
      expect(within(centerRegion).getByRole("alert")).toHaveTextContent(
        "入力内容を確認してください。",
      );
    });
    expect(within(centerRegion).getByRole("alert").textContent).not.toContain(
      "未来日の検査値は登録できません。",
    );
  });
});
