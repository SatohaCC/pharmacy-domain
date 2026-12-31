import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PatientDetailContainer } from "./PatientDetailContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/patients/pat_827000000001",
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const PATIENT_REF = "pat_827000000001";

const tenantAuthUser = {
  id: "user-pharmacist-1",
  email: null,
  login_id: "pharmacist1",
  display_name: "担当 薬剤師",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: ["store_staff"],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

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
    public_ref: "cev_827000000002",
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

function prescriptionMatrixResponse({
  hasMore = false,
  totalConfirmedCount = 3,
  includeForbiddenExtraFields = false,
}: {
  hasMore?: boolean;
  totalConfirmedCount?: number;
  includeForbiddenExtraFields?: boolean;
} = {}) {
  return Response.json({
    patient_ref: PATIENT_REF,
    columns: [
      {
        event_ref: "cev_827000000003",
        prescription_date: "2027-01-15",
        occurred_at: "2027-01-15T11:00:00+09:00",
        store_id: "store-b",
        store_name: "さくら支店",
        event_type_name: "処方箋受付",
      },
      {
        event_ref: "cev_827000000002",
        prescription_date: "2027-01-15",
        occurred_at: "2027-01-15T09:00:00+09:00",
        store_id: "store-a",
        store_name: "さくら本店",
        event_type_name: "処方箋受付",
      },
      {
        event_ref: "cev_827000000001",
        prescription_date: "2027-01-10",
        occurred_at: "2027-01-10T10:00:00+09:00",
        store_id: "store-a",
        store_name: "さくら本店",
        event_type_name: "処方箋受付",
      },
    ],
    rows: [
      {
        medication_name: "アムロジピン錠5mg",
        cells: [
          {
            dosage: "朝食後",
            dose_per_time: "1錠",
            frequency_per_day: "1回",
            days: "30日",
          },
          {
            dosage: "朝食後",
            dose_per_time: "0.5錠",
            frequency_per_day: "1回",
            days: "7日",
          },
          null,
        ],
      },
      {
        medication_name: "ロスバスタチン",
        cells: [
          {
            dosage: "夕食後",
            dose_per_time: "1錠",
            frequency_per_day: "1回",
            days: "14日",
          },
          null,
          {
            dosage: "就寝前",
            dose_per_time: "2錠",
            frequency_per_day: "1回",
            days: "28日",
          },
        ],
      },
    ],
    total_confirmed_count: totalConfirmedCount,
    has_more: hasMore,
    ...(includeForbiddenExtraFields
      ? {
          patient_id: "patient-secret-827",
          clinical_profile_number: "profile-secret-827",
          insurance_number: "insurance-secret-827",
          rececon_patient_id: "rececon-secret-827",
        }
      : {}),
  });
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}`);
});

describe("患者詳細フッター「過去処方マトリクス」（Issue #827）", () => {
  it("AC-01 / AC-02 / AC-06: フッターに過去処方マトリクスと使用薬剤履歴が表示され選択でマトリクスへ切替わり後続切り出し3機能は非表示のままにする", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const matrixUrls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/prescription-matrix`)) {
        matrixUrls.push(url);
        return prescriptionMatrixResponse({ includeForbiddenExtraFields: true });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    const { container } = render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    const centerRegion = screen.getByRole("region", { name: "履歴表示" });

    // AC-01 / AC-06: 既存6機能に「処方監査」が加わり、残る切り出し1機能は非表示のまま。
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

    // AC-01: フッターから「過去処方マトリクス」を選ぶと中央カラムが切り替わり集約 API を呼ぶ。
    const matrixTab = within(footerBar).getByRole("tab", { name: "過去処方マトリクス" });
    await user.click(matrixTab);
    expect(matrixTab).toHaveAttribute("aria-selected", "true");
    expect(within(centerRegion).getByRole("tabpanel")).toHaveAttribute(
      "aria-labelledby",
      "patient-detail-tab-prescription_matrix",
    );

    const matrixTable = await within(centerRegion).findByRole("table", {
      name: "過去処方マトリクス",
    });
    await waitFor(() => {
      expect(matrixUrls).toHaveLength(1);
    });
    expect(matrixUrls[0]).toContain(
      `/api/tenant/medication-history/stores/store-a/patients/${PATIENT_REF}/prescription-matrix`,
    );

    // AC-01: 列は左端が最新で同日複数受付（さくら支店・さくら本店）が列分離される。
    const columnHeaders = within(matrixTable).getAllByRole("columnheader");
    expect(columnHeaders).toHaveLength(4);
    expect(columnHeaders[0]?.textContent).toContain("薬剤名");
    expect(columnHeaders[1]?.textContent).toContain("2027-01-15");
    expect(columnHeaders[1]?.textContent).toContain("さくら支店");
    expect(columnHeaders[2]?.textContent).toContain("2027-01-15");
    expect(columnHeaders[2]?.textContent).toContain("さくら本店");
    expect(columnHeaders[3]?.textContent).toContain("2027-01-10");

    // AC-02: 行は薬剤名昇順、セルは用量（1回量・頻度・用法）と日数を表示し未処方セルは空欄。
    const rowHeaders = within(matrixTable).getAllByRole("rowheader");
    expect(rowHeaders.map((header) => header.textContent?.trim())).toEqual([
      "アムロジピン錠5mg",
      "ロスバスタチン",
    ]);
    const bodyRows = within(matrixTable).getAllByRole("row").slice(1);
    const amlodipineCells = within(bodyRows[0] as HTMLElement).getAllByRole("cell");
    expect(amlodipineCells).toHaveLength(3);
    expect(amlodipineCells[0]?.textContent).toContain("1錠");
    expect(amlodipineCells[0]?.textContent).toContain("1回");
    expect(amlodipineCells[0]?.textContent).toContain("30日");
    expect(amlodipineCells[1]?.textContent).toContain("0.5錠");
    expect(amlodipineCells[1]?.textContent).toContain("7日");
    expect(amlodipineCells[2]?.textContent?.trim()).toBe("");

    const rosuvastatinCells = within(bodyRows[1] as HTMLElement).getAllByRole("cell");
    expect(rosuvastatinCells).toHaveLength(3);
    expect(rosuvastatinCells[0]?.textContent).toContain("14日");
    expect(rosuvastatinCells[1]?.textContent?.trim()).toBe("");
    expect(rosuvastatinCells[2]?.textContent).toContain("2錠");
    expect(rosuvastatinCells[2]?.textContent).toContain("28日");

    // AC-05: 禁止識別子や書込操作 UI を画面・URL に露出しない（閲覧専用）。
    expect(container.innerHTML).not.toMatch(/(?:patient|profile|insurance|rececon)-secret-827/);
    expect(window.location.href).not.toContain("patient-secret-827");
    expect(within(centerRegion).queryByRole("button", { name: "下書きを保存" })).toBeNull();
    expect(within(centerRegion).queryByRole("button", { name: "確定を実行" })).toBeNull();

    // AC-06: 既存のタイムライン・サマリータブへ戻して切替が壊れていないことを確認する。
    await user.click(within(footerBar).getByRole("tab", { name: "サマリー" }));
    expect(within(centerRegion).getByText(/ペニシリン/)).toBeVisible();
    await user.click(within(footerBar).getByRole("tab", { name: "タイムライン" }));
    expect(within(centerRegion).getByText("最新の確定済み指導メモ")).toBeVisible();
  });

  it("AC-01 / INV-E5: 直近50受付分を超過する場合は上限案内を表示する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/prescription-matrix`)) {
        return prescriptionMatrixResponse({ hasMore: true, totalConfirmedCount: 55 });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "過去処方マトリクス" }));

    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    expect(await within(centerRegion).findByText(/直近50/)).toBeVisible();
  });

  it("AC-01: 確定済み処方が0件の場合は空状態メッセージを表示する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/prescription-matrix`)) {
        return Response.json({
          patient_ref: PATIENT_REF,
          columns: [],
          rows: [],
          total_confirmed_count: 0,
          has_more: false,
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "過去処方マトリクス" }));

    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    expect(
      await within(centerRegion).findByText(/確定済み.*処方.*ありません|過去処方がありません/),
    ).toBeVisible();
  });

  it("AC-01: 過去処方マトリクスの取得に失敗した場合はエラー表示し表を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/prescription-matrix`)) {
        throw new Error("network failure");
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "過去処方マトリクス" }));

    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    expect(await within(centerRegion).findByRole("alert")).toBeVisible();
    expect(within(centerRegion).queryByRole("table", { name: "過去処方マトリクス" })).toBeNull();
  });

  it("AC-01: 列はあるが薬剤が0件の場合は空状態メッセージを表示し行のない表を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}/prescription-matrix`)) {
        return Response.json({
          patient_ref: PATIENT_REF,
          columns: [
            {
              event_ref: "cev_827000000003",
              prescription_date: "2027-01-15",
              occurred_at: "2027-01-15T11:00:00+09:00",
              store_id: "store-a",
              store_name: "さくら本店",
              event_type_name: "処方箋受付",
            },
          ],
          rows: [],
          total_confirmed_count: 1,
          has_more: false,
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "過去処方マトリクス" }));

    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    expect(
      await within(centerRegion).findByText(/確定済み.*処方.*ありません|過去処方がありません/),
    ).toBeVisible();
    expect(within(centerRegion).queryByRole("table", { name: "過去処方マトリクス" })).toBeNull();
  });
});
