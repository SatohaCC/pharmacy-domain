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
  offset = 0,
  totalConfirmedCount = 4,
  hasOlder = offset === 0,
  hasNewer = offset > 0,
  includeForbiddenExtraFields = false,
}: {
  offset?: number;
  totalConfirmedCount?: number;
  hasOlder?: boolean;
  hasNewer?: boolean;
  includeForbiddenExtraFields?: boolean;
} = {}) {
  const columns =
    offset === 0
      ? [
          {
            event_ref: "cev_827000000002",
            prescription_date: "2027-01-10",
            occurred_at: "2027-01-10T10:00:00+09:00",
            store_id: "store-a",
            store_name: "さくら本店",
            event_type_name: "処方箋受付",
            is_latest: false,
          },
          {
            event_ref: "cev_827000000003",
            prescription_date: "2027-01-15",
            occurred_at: "2027-01-15T09:00:00+09:00",
            store_id: "store-a",
            store_name: "さくら本店",
            event_type_name: "処方箋受付",
            is_latest: false,
          },
          {
            event_ref: "cev_827000000004",
            prescription_date: "2027-01-15",
            occurred_at: "2027-01-15T11:00:00+09:00",
            store_id: "store-b",
            store_name: "さくら支店",
            event_type_name: "処方箋受付",
            is_latest: true,
          },
        ]
      : [
          {
            event_ref: "cev_827000000001",
            prescription_date: "2027-01-05",
            occurred_at: "2027-01-05T10:00:00+09:00",
            store_id: "store-a",
            store_name: "さくら本店",
            event_type_name: "処方箋受付",
            is_latest: false,
          },
          {
            event_ref: "cev_827000000002",
            prescription_date: "2027-01-10",
            occurred_at: "2027-01-10T10:00:00+09:00",
            store_id: "store-a",
            store_name: "さくら本店",
            event_type_name: "処方箋受付",
            is_latest: false,
          },
          {
            event_ref: "cev_827000000004",
            prescription_date: "2027-01-15",
            occurred_at: "2027-01-15T11:00:00+09:00",
            store_id: "store-b",
            store_name: "さくら支店",
            event_type_name: "処方箋受付",
            is_latest: true,
          },
        ];

  const groups =
    offset === 0
      ? [
          {
            usage_label: "夕食後",
            rows: [
              {
                medication_name: "ロスバスタチン",
                cells: [
                  null,
                  {
                    dosage: "夕食後",
                    dose_per_time: "1錠",
                    frequency_per_day: "1回",
                    days: "14日",
                    previous: null,
                  },
                  {
                    dosage: "夕食後",
                    dose_per_time: "1錠",
                    frequency_per_day: "1回",
                    days: "14日",
                    previous: {
                      dosage: "夕食後",
                      dose_per_time: "1錠",
                      frequency_per_day: "1回",
                      days: "14日",
                    },
                  },
                ],
              },
            ],
          },
          {
            usage_label: "朝食後",
            rows: [
              {
                medication_name: "アムロジピン錠5mg",
                cells: [
                  null,
                  {
                    dosage: "朝食後",
                    dose_per_time: "0.5錠",
                    frequency_per_day: "1回",
                    days: "7日",
                    previous: null,
                  },
                  {
                    dosage: "朝食後",
                    dose_per_time: "1錠",
                    frequency_per_day: "1回",
                    days: "30日",
                    previous: {
                      dosage: "朝食後",
                      dose_per_time: "0.5錠",
                      frequency_per_day: "1回",
                      days: "7日",
                    },
                  },
                ],
              },
              {
                medication_name: "メトホルミン錠250mg",
                cells: [
                  {
                    dosage: "朝食後",
                    dose_per_time: "1錠",
                    frequency_per_day: "1回",
                    days: "14日",
                    previous: null,
                  },
                  null,
                  null,
                ],
              },
            ],
          },
        ]
      : [
          {
            usage_label: "朝食後",
            rows: [
              {
                medication_name: "アムロジピン錠5mg",
                cells: [
                  {
                    dosage: "朝食後",
                    dose_per_time: "0.5錠",
                    frequency_per_day: "1回",
                    days: "7日",
                    previous: null,
                  },
                  null,
                  {
                    dosage: "朝食後",
                    dose_per_time: "1錠",
                    frequency_per_day: "1回",
                    days: "30日",
                    previous: {
                      dosage: "朝食後",
                      dose_per_time: "0.5錠",
                      frequency_per_day: "1回",
                      days: "7日",
                    },
                  },
                ],
              },
            ],
          },
        ];

  return Response.json({
    patient_ref: PATIENT_REF,
    columns,
    groups,
    total_confirmed_count: totalConfirmedCount,
    offset,
    has_older: hasOlder,
    has_newer: hasNewer,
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

describe("患者詳細フッター「過去処方マトリクス」（Issue #827 / #974）", () => {
  it("AC-01〜AC-07: 右端最新の3列表示・用法グループ化・最新列強調・縞模様・変更バッジ・空セル「-」・禁止識別子非露出とタブ切替を検証する", async () => {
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
        const parsed = new URL(url, "http://localhost");
        const offset = Number(parsed.searchParams.get("offset") ?? "0");
        return prescriptionMatrixResponse({
          offset,
          totalConfirmedCount: 4,
          includeForbiddenExtraFields: true,
        });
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

    // 既存6機能に「処方監査」が加わり、残る切り出し1機能は非表示のまま。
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

    // フッターから「過去処方マトリクス」を選ぶと中央カラムが切り替わり集約 API を呼ぶ。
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

    // AC-07: 旧「直近50件」の注記は撤去されている。
    expect(within(centerRegion).queryByText(/直近50/)).toBeNull();

    // AC-01 / AC-03: 列は左から古い順・右端最新、最新列ヘッダーが強調され日付と店舗名が2段表示される。
    const columnHeaders = within(matrixTable).getAllByRole("columnheader");
    expect(columnHeaders).toHaveLength(4);
    expect(columnHeaders[0]?.textContent).toContain("薬剤名");
    expect(columnHeaders[1]?.textContent).toContain("2027-01-10");
    expect(columnHeaders[1]?.textContent).toContain("さくら本店");
    expect(columnHeaders[1]).not.toHaveAttribute("data-latest", "true");
    expect(columnHeaders[2]?.textContent).toContain("2027-01-15");
    expect(columnHeaders[2]?.textContent).toContain("さくら本店");
    expect(columnHeaders[2]).not.toHaveAttribute("data-latest", "true");
    const latestHeader = columnHeaders[3] as HTMLElement;
    expect(latestHeader).toHaveAttribute("data-latest", "true");
    expect(latestHeader.textContent).toContain("2027-01-15");
    expect(latestHeader.textContent).toContain("さくら支店");
    expect(within(latestHeader).getByText("2027-01-15")).not.toBe(
      within(latestHeader).getByText("さくら支店"),
    );
    // AC-03: 日付と店舗名は2段（別行要素）で表示され、間隔の空白テキストで分けられていない。
    const headerLines = latestHeader.querySelectorAll("[data-matrix-header-line='true']");
    expect(Array.from(headerLines).map((line) => line.textContent)).toEqual([
      "2027-01-15",
      "さくら支店",
    ]);
    expect(latestHeader.textContent).toBe("2027-01-15さくら支店");

    // AC-02: 用法グループ見出し行が表示され、グループ内の行は薬剤名昇順に並ぶ（バックエンドの返却順どおり）。
    const groupHeaderRows = matrixTable.querySelectorAll("tr[data-matrix-group-header='true']");
    expect(Array.from(groupHeaderRows).map((row) => row.textContent?.trim())).toEqual([
      "夕食後",
      "朝食後",
    ]);
    // 用法グループ見出しは行グループの見出しとして支援技術へ公開される。
    const groupHeaderCells = Array.from(groupHeaderRows).map((row) =>
      within(row as HTMLElement).getByRole("rowheader"),
    );
    expect(groupHeaderCells.map((cell) => cell.textContent?.trim())).toEqual(["夕食後", "朝食後"]);
    for (const groupHeaderCell of groupHeaderCells) {
      expect(groupHeaderCell).toHaveAttribute("scope", "rowgroup");
    }
    const dataRows = Array.from(matrixTable.querySelectorAll("tbody tr")).filter(
      (row) => row.getAttribute("data-matrix-group-header") !== "true",
    );
    const rowHeaders = dataRows.map((row) => within(row as HTMLElement).getByRole("rowheader"));
    expect(rowHeaders.map((header) => header.textContent?.trim())).toEqual([
      "ロスバスタチン",
      "アムロジピン錠5mg",
      "メトホルミン錠250mg",
    ]);

    // AC-04: データ行に縞模様が適用され、最新列セルがハイライトされる。
    expect(dataRows).toHaveLength(3);
    expect(dataRows[0]).toHaveAttribute("data-striped", "false");
    expect(dataRows[1]).toHaveAttribute("data-striped", "true");
    expect(dataRows[2]).toHaveAttribute("data-striped", "false");

    // AC-05 / AC-06: ロスバスタチン（空「-」・新規バッジなし・同値バッジなし）
    const rosuvastatinCells = within(dataRows[0] as HTMLElement).getAllByRole("cell");
    expect(rosuvastatinCells).toHaveLength(3);
    expect(rosuvastatinCells[0]?.textContent?.trim()).toBe("-");
    expect(rosuvastatinCells[1]?.textContent).toBe("1錠");
    expect(rosuvastatinCells[1]?.querySelector("[data-change-badge='true']")).toBeNull();
    expect(rosuvastatinCells[2]).toHaveAttribute("data-latest", "true");
    expect(rosuvastatinCells[2]?.textContent).toBe("1錠");
    expect(rosuvastatinCells[2]?.querySelector("[data-change-badge='true']")).toBeNull();

    // AC-05 / AC-06: アムロジピン（空「-」・新規バッジなし・変更バッジ「<s>前回</s> ➔ 今回」）
    const amlodipineCells = within(dataRows[1] as HTMLElement).getAllByRole("cell");
    expect(amlodipineCells[0]?.textContent?.trim()).toBe("-");
    expect(amlodipineCells[1]?.textContent).toContain("0.5錠");
    expect(amlodipineCells[1]?.querySelector("[data-change-badge='true']")).toBeNull();
    const latestAmlodipineCell = amlodipineCells[2] as HTMLElement;
    expect(latestAmlodipineCell).toHaveAttribute("data-latest", "true");
    const changeBadge = latestAmlodipineCell.querySelector("[data-change-badge='true']");
    expect(changeBadge).not.toBeNull();
    expect(changeBadge?.querySelector("s, del")?.textContent).toContain("0.5錠");
    expect(changeBadge?.textContent).toContain("➔");
    expect(changeBadge?.textContent).toContain("1錠");
    expect(changeBadge?.textContent).not.toContain("30日");

    // AC-05 / AC-06: メトホルミン（最古列は通常表示・消失した列は「-」）
    const metforminCells = within(dataRows[2] as HTMLElement).getAllByRole("cell");
    expect(metforminCells[0]?.textContent).toBe("1錠");
    expect(metforminCells[0]?.querySelector("[data-change-badge='true']")).toBeNull();
    expect(metforminCells[1]?.textContent?.trim()).toBe("-");
    expect(metforminCells[2]?.textContent?.trim()).toBe("-");

    // AC-01: 初期位置は「次へ」無効・「前へ」有効。「前へ」で左2列が遡り右端最新は固定。
    const prevButton = within(centerRegion).getByRole("button", { name: "前へ" });
    const nextButton = within(centerRegion).getByRole("button", { name: "次へ" });
    expect(prevButton).toBeEnabled();
    expect(nextButton).toBeDisabled();

    await user.click(prevButton);
    await waitFor(() => {
      expect(matrixUrls.some((url) => url.includes("offset=1"))).toBe(true);
    });
    const shiftedTable = await within(centerRegion).findByRole("table", {
      name: "過去処方マトリクス",
    });
    await waitFor(() => {
      const shiftedHeaders = within(shiftedTable).getAllByRole("columnheader");
      expect(shiftedHeaders[1]?.textContent).toContain("2027-01-05");
      expect(shiftedHeaders[2]?.textContent).toContain("2027-01-10");
      expect(shiftedHeaders[3]?.textContent).toContain("2027-01-15");
      expect(shiftedHeaders[3]?.textContent).toContain("さくら支店");
      expect(shiftedHeaders[3]).toHaveAttribute("data-latest", "true");
    });
    expect(within(centerRegion).getByRole("button", { name: "前へ" })).toBeDisabled();
    expect(within(centerRegion).getByRole("button", { name: "次へ" })).toBeEnabled();

    // 「次へ」で初期位置へ戻る。
    await user.click(within(centerRegion).getByRole("button", { name: "次へ" }));
    await waitFor(() => {
      expect(within(centerRegion).getByRole("button", { name: "次へ" })).toBeDisabled();
      expect(within(centerRegion).getByRole("button", { name: "前へ" })).toBeEnabled();
    });

    // 禁止識別子や書込操作 UI を画面・URL に露出しない（閲覧専用）。
    expect(container.innerHTML).not.toMatch(/(?:patient|profile|insurance|rececon)-secret-827/);
    expect(window.location.href).not.toContain("patient-secret-827");
    expect(within(centerRegion).queryByRole("button", { name: "下書きを保存" })).toBeNull();
    expect(within(centerRegion).queryByRole("button", { name: "確定を実行" })).toBeNull();

    // 既存のタイムライン・サマリータブへ戻して切替が壊れていないことを確認する。
    await user.click(within(footerBar).getByRole("tab", { name: "サマリー" }));
    expect(within(centerRegion).getByText(/ペニシリン/)).toBeVisible();
    await user.click(within(footerBar).getByRole("tab", { name: "タイムライン" }));
    expect(within(centerRegion).getByRole("heading", { name: "タイムライン" })).toBeVisible();
  });

  it("AC-01: 確定済み処方が3回未満の場合はある分だけ表示し「前へ」「次へ」を無効化する", async () => {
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
              event_ref: "cev_827000000001",
              prescription_date: "2027-01-10",
              occurred_at: "2027-01-10T10:00:00+09:00",
              store_id: "store-a",
              store_name: "さくら本店",
              event_type_name: "処方箋受付",
              is_latest: false,
            },
            {
              event_ref: "cev_827000000002",
              prescription_date: "2027-01-15",
              occurred_at: "2027-01-15T11:00:00+09:00",
              store_id: "store-b",
              store_name: "さくら支店",
              event_type_name: "処方箋受付",
              is_latest: true,
            },
          ],
          groups: [
            {
              usage_label: "用法未設定",
              rows: [
                {
                  medication_name: "カロナール錠200",
                  cells: [
                    null,
                    {
                      dosage: "",
                      dose_per_time: "2錠",
                      frequency_per_day: "",
                      days: "5回分",
                      previous: null,
                    },
                  ],
                },
              ],
            },
          ],
          total_confirmed_count: 2,
          offset: 0,
          has_older: false,
          has_newer: false,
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
    const matrixTable = await within(centerRegion).findByRole("table", {
      name: "過去処方マトリクス",
    });
    expect(within(matrixTable).getAllByRole("columnheader")).toHaveLength(3);
    expect(within(centerRegion).getByRole("button", { name: "前へ" })).toBeDisabled();
    expect(within(centerRegion).getByRole("button", { name: "次へ" })).toBeDisabled();
    expect(within(matrixTable).getByText("用法未設定")).toBeVisible();
  });

  it("AC-07: 確定済み処方が0件の場合は空状態メッセージを表示する", async () => {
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
          groups: [],
          total_confirmed_count: 0,
          offset: 0,
          has_older: false,
          has_newer: false,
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

  it("AC-07: 過去処方マトリクスの取得に失敗した場合はエラー表示し表を表示しない", async () => {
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

  it("AC-07: 列はあるが薬剤が0件の場合は空状態メッセージを表示し行のない表を表示しない", async () => {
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
              is_latest: true,
            },
          ],
          groups: [],
          total_confirmed_count: 1,
          offset: 0,
          has_older: false,
          has_newer: false,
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

  it("AC-01/AC-07: 表示窓に薬剤がなくても「前へ」「次へ」で遡行・復帰できる", async () => {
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
        const parsed = new URL(url, "http://localhost");
        const offset = Number(parsed.searchParams.get("offset") ?? "0");
        // 表示窓の列はあるが薬剤が0件の空状態でも、遡行可否に応じてナビゲーションが使えること。
        return Response.json({
          patient_ref: PATIENT_REF,
          columns: [
            {
              event_ref: "cev_827000000004",
              prescription_date: "2027-01-15",
              occurred_at: "2027-01-15T11:00:00+09:00",
              store_id: "store-b",
              store_name: "さくら支店",
              event_type_name: "処方箋受付",
              is_latest: true,
            },
          ],
          groups: [],
          total_confirmed_count: 4,
          offset,
          has_older: offset === 0,
          has_newer: offset > 0,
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
    expect(within(centerRegion).getByRole("button", { name: "前へ" })).toBeEnabled();
    expect(within(centerRegion).getByRole("button", { name: "次へ" })).toBeDisabled();

    // 空状態でも「前へ」で過去へ遡れ、遡行先では「次へ」で戻れる。
    await user.click(within(centerRegion).getByRole("button", { name: "前へ" }));
    await waitFor(() => {
      expect(matrixUrls.some((url) => url.includes("offset=1"))).toBe(true);
      expect(within(centerRegion).getByRole("button", { name: "前へ" })).toBeDisabled();
      expect(within(centerRegion).getByRole("button", { name: "次へ" })).toBeEnabled();
    });

    await user.click(within(centerRegion).getByRole("button", { name: "次へ" }));
    await waitFor(() => {
      expect(within(centerRegion).getByRole("button", { name: "前へ" })).toBeEnabled();
      expect(within(centerRegion).getByRole("button", { name: "次へ" })).toBeDisabled();
    });
  });

  it("AC-01: 店舗を切り替えると遡行位置が初期位置へ戻る", async () => {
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
        const parsed = new URL(url, "http://localhost");
        const offset = Number(parsed.searchParams.get("offset") ?? "0");
        return prescriptionMatrixResponse({ offset, totalConfirmedCount: 4 });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      return Response.json([]);
    });

    const { rerender } = render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "過去処方マトリクス" }));
    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    await within(centerRegion).findByRole("table", { name: "過去処方マトリクス" });

    // 「前へ」で遡行させる。
    await user.click(within(centerRegion).getByRole("button", { name: "前へ" }));
    await waitFor(() => {
      expect(
        matrixUrls.some((url) => url.includes("/stores/store-a/") && url.includes("offset=1")),
      ).toBe(true);
    });

    // 店舗を切り替えると遡行位置は初期位置（offset=0）へ戻る。
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-b`);
    rerender(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );
    await waitFor(() => {
      expect(
        matrixUrls.some((url) => url.includes("/stores/store-b/") && url.includes("offset=0")),
      ).toBe(true);
    });
    expect(
      matrixUrls.some((url) => url.includes("/stores/store-b/") && url.includes("offset=1")),
    ).toBe(false);
  });

  it("AC-01: APIがoffsetをクランプした場合はレスポンスのoffsetを基準に「次へ」で戻る", async () => {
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
        const parsed = new URL(url, "http://localhost");
        const requestedOffset = Number(parsed.searchParams.get("offset") ?? "0");
        // 総件数が減って最大offsetが1になった場面を模し、要求3は1へクランプされる。
        const effectiveOffset = requestedOffset === 3 ? 1 : requestedOffset;
        return prescriptionMatrixResponse({
          offset: effectiveOffset,
          totalConfirmedCount: 4,
          hasOlder: requestedOffset < 3,
          hasNewer: effectiveOffset > 0,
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
    await within(centerRegion).findByRole("table", { name: "過去処方マトリクス" });

    // 要求offset=3まで「前へ」で遡り、APIが1へクランプした表示になる。
    for (const requestedOffset of [1, 2, 3]) {
      await user.click(within(centerRegion).getByRole("button", { name: "前へ" }));
      await waitFor(() => {
        expect(matrixUrls.some((url) => url.includes(`offset=${requestedOffset}`))).toBe(true);
      });
    }
    await waitFor(() => {
      expect(within(centerRegion).getByRole("button", { name: "前へ" })).toBeDisabled();
      expect(within(centerRegion).getByRole("button", { name: "次へ" })).toBeEnabled();
    });

    // レスポンスのoffset=1を基準に「次へ」を要求するため、同じ表示を繰り返さずoffset=0へ戻る。
    const urlsBeforeNext = matrixUrls.length;
    await user.click(within(centerRegion).getByRole("button", { name: "次へ" }));
    await waitFor(() => {
      expect(matrixUrls.length).toBeGreaterThan(urlsBeforeNext);
      expect(matrixUrls[matrixUrls.length - 1]).toContain("offset=0");
    });
    await waitFor(() => {
      const table = within(centerRegion).getByRole("table", { name: "過去処方マトリクス" });
      expect(within(table).getAllByRole("columnheader")[1]?.textContent).toContain("2027-01-10");
      expect(within(centerRegion).getByRole("button", { name: "次へ" })).toBeDisabled();
      expect(within(centerRegion).getByRole("button", { name: "前へ" })).toBeEnabled();
    });
  });
});
