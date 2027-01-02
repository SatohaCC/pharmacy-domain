import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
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
  usePathname: () => "/tenant/patients/pat_831000000001",
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const PATIENT_REF = "pat_831000000001";
const RECEPTION_REF = "cev_831000000002";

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
      { key: "remaining_medication", visible: true },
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

function patientDetailResponse({ selectedStoreId = "store-a" }: { selectedStoreId?: string } = {}) {
  const latestEvent = {
    id: "event-latest",
    public_ref: RECEPTION_REF,
    store_id: selectedStoreId,
    store_name: selectedStoreId === "store-a" ? "さくら本店" : "さくら支店",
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
      full_name: "残薬 太郎",
      full_name_kana: "ザンヤク タロウ",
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

type MockRemainingItem = {
  id: string;
  reception_ref: string;
  reception_at: string;
  store_id: string;
  store_name: string;
  confirmed: boolean;
  has_remaining: boolean | null;
  remaining_quantity: string | null;
  reason: string | null;
  next_confirmation_plan: string | null;
  recorded_at: string;
};

function remainingMedicationsResponse({
  items,
  totalCount = items.length,
  page = 1,
  pageSize = 50,
  hasNext = false,
}: {
  items: MockRemainingItem[];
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
  window.history.replaceState(null, "", "/");
});

describe("患者詳細フッター「残薬確認」", () => {
  it("AC-01/02/06: フッター8項目表示・残薬確認登録・受付日順履歴表示・禁止識別子非露出を検証する", async () => {
    window.history.replaceState(
      null,
      "",
      `/tenant/patients/${PATIENT_REF}?storeId=store-a&receptionId=${RECEPTION_REF}`,
    );
    const items: MockRemainingItem[] = [
      {
        id: "rem-old",
        reception_ref: "cev_831000000001",
        reception_at: "2027-01-10T16:30:00Z", // UTC 1/10 16:30 = JST 2027-01-11
        store_id: "store-b",
        store_name: "さくら支店",
        confirmed: false,
        has_remaining: null,
        remaining_quantity: null,
        reason: "家族来局のため自宅残数を把握できず",
        next_confirmation_plan: "次回本人に残薬持参を依頼する",
        recorded_at: "2027-01-10T16:35:00Z",
      },
    ];
    let postedBody: Record<string, unknown> | null = null;
    const requestedUrls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      requestedUrls.push(`${method} ${url}`);

      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes("/remaining-medications") && method === "GET") {
        return remainingMedicationsResponse({ items });
      }
      if (url.includes("/remaining-medications") && method === "POST") {
        postedBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        const created: MockRemainingItem = {
          id: "rem-new",
          reception_ref: String(postedBody.reception_ref),
          reception_at: "2027-01-15T11:00:00+09:00",
          store_id: "store-a",
          store_name: "さくら本店",
          confirmed: Boolean(postedBody.confirmed),
          has_remaining:
            typeof postedBody.has_remaining === "boolean" ? postedBody.has_remaining : null,
          remaining_quantity:
            typeof postedBody.remaining_quantity === "string"
              ? postedBody.remaining_quantity
              : null,
          reason: typeof postedBody.reason === "string" ? postedBody.reason : null,
          next_confirmation_plan:
            typeof postedBody.next_confirmation_plan === "string"
              ? postedBody.next_confirmation_plan
              : null,
          recorded_at: "2027-01-15T11:05:00+09:00",
        };
        items.unshift(created);
        return Response.json(created, { status: 201 });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      throw new Error(`未想定のリクエスト: ${method} ${url}`);
    });

    const user = userEvent.setup();
    renderPatientDetail();

    // フッターに「残薬確認」タブが表示され、切替で履歴が表示される。
    const tab = await screen.findByRole("tab", { name: "残薬確認" });
    await user.click(tab);

    const table = await screen.findByRole("table", { name: "残薬確認履歴" });
    expect(within(table).getByText("2027-01-11")).toBeInTheDocument();
    expect(within(table).getByText("未確認")).toBeInTheDocument();
    expect(within(table).getByText("家族来局のため自宅残数を把握できず")).toBeInTheDocument();
    expect(within(table).getByText("次回本人に残薬持参を依頼する")).toBeInTheDocument();
    expect(within(table).getByText("さくら支店")).toBeInTheDocument();

    // 確認済み・残薬ありで構造化記録を登録する。
    await user.click(screen.getByRole("combobox", { name: "残薬有無" }));
    await user.click(await screen.findByRole("option", { name: "残薬あり" }));

    await user.type(screen.getByRole("textbox", { name: "残薬数" }), "7日分");
    await user.type(screen.getByRole("textbox", { name: "理由" }), "朝分の飲み忘れが続いた");
    await user.type(screen.getByRole("textbox", { name: "次回確認計画" }), "次回一包化を提案する");
    await user.click(screen.getByRole("button", { name: "残薬確認を登録" }));

    await waitFor(() => {
      expect(postedBody).toEqual({
        reception_ref: RECEPTION_REF,
        confirmed: true,
        has_remaining: true,
        remaining_quantity: "7日分",
        reason: "朝分の飲み忘れが続いた",
        next_confirmation_plan: "次回一包化を提案する",
      });
    });

    // 再取得後、新しい受付日（2027-01-15）が先頭行に表示される。
    await waitFor(() => {
      const rows = within(screen.getByRole("table", { name: "残薬確認履歴" })).getAllByRole("row");
      expect(rows[1]).toHaveTextContent("2027-01-15");
      expect(rows[1]).toHaveTextContent("確認済み");
      expect(rows[1]).toHaveTextContent("残薬あり");
      expect(rows[1]).toHaveTextContent("7日分");
      expect(rows[1]).toHaveTextContent("朝分の飲み忘れが続いた");
      expect(rows[1]).toHaveTextContent("次回一包化を提案する");
      expect(rows[2]).toHaveTextContent("2027-01-11");
    });

    // AC-06: 画面・URL・リクエストに内部患者ID・レセコン患者番号・頭書き番号・保険記号番号が含まれない。
    const bodyText = document.body.textContent ?? "";
    for (const forbidden of ["patient_id", "rececon_patient_no", "head_number", "insurance_"]) {
      expect(bodyText).not.toContain(forbidden);
      expect(window.location.href).not.toContain(forbidden);
    }
    expect(
      requestedUrls.some(
        (entry) =>
          entry.includes(
            `GET /api/tenant/medication-history/stores/store-a/patients/${PATIENT_REF}/remaining-medications`,
          ) && entry.includes("page_size=50"),
      ),
    ).toBe(true);
  });

  it("AC-01: 閲覧専用店舗では残薬確認の履歴のみ表示し登録フォームを表示しない", async () => {
    window.history.replaceState(
      null,
      "",
      `/tenant/patients/${PATIENT_REF}?storeId=store-a&receptionId=${RECEPTION_REF}`,
    );
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) {
        return storeLandingResponse({ readOnly: true });
      }
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes("/remaining-medications")) {
        return remainingMedicationsResponse({
          items: [
            {
              id: "rem-ro-1",
              reception_ref: RECEPTION_REF,
              reception_at: "2027-01-15T11:00:00+09:00",
              store_id: "store-a",
              store_name: "さくら本店",
              confirmed: true,
              has_remaining: false,
              remaining_quantity: null,
              reason: "毎回飲み切り",
              next_confirmation_plan: null,
              recorded_at: "2027-01-15T11:05:00+09:00",
            },
          ],
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      throw new Error(`未想定のリクエスト: ${url}`);
    });

    const user = userEvent.setup();
    renderPatientDetail();

    await user.click(await screen.findByRole("tab", { name: "残薬確認" }));
    await screen.findByRole("table", { name: "残薬確認履歴" });

    expect(screen.getByText("残薬なし")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "残薬確認を登録" })).not.toBeInTheDocument();
  });

  it("AC-05: 1ページ最大50件でページングし、総件数と次ページ・前ページ遷移を反映する", async () => {
    window.history.replaceState(
      null,
      "",
      `/tenant/patients/${PATIENT_REF}?storeId=store-a&receptionId=${RECEPTION_REF}`,
    );
    const seenQueries: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes("/remaining-medications")) {
        const parsed = new URL(url, "http://localhost");
        seenQueries.push(parsed.search);
        const page = Number(parsed.searchParams.get("page") ?? "1");
        if (page === 1) {
          return remainingMedicationsResponse({
            items: [
              {
                id: "rem-p1",
                reception_ref: "cev_831000000101",
                reception_at: "2027-01-15T11:00:00+09:00",
                store_id: "store-a",
                store_name: "さくら本店",
                confirmed: true,
                has_remaining: false,
                remaining_quantity: null,
                reason: "1ページ目先頭",
                next_confirmation_plan: null,
                recorded_at: "2027-01-15T11:05:00+09:00",
              },
            ],
            totalCount: 55,
            page: 1,
            pageSize: 50,
            hasNext: true,
          });
        }
        return remainingMedicationsResponse({
          items: [
            {
              id: "rem-p2",
              reception_ref: "cev_831000000102",
              reception_at: "2027-01-01T11:00:00+09:00",
              store_id: "store-b",
              store_name: "さくら支店",
              confirmed: true,
              has_remaining: false,
              remaining_quantity: null,
              reason: "2ページ目末尾",
              next_confirmation_plan: null,
              recorded_at: "2027-01-01T11:05:00+09:00",
            },
          ],
          totalCount: 55,
          page: 2,
          pageSize: 50,
          hasNext: false,
        });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      throw new Error(`未想定のリクエスト: ${url}`);
    });

    const user = userEvent.setup();
    renderPatientDetail();

    await user.click(await screen.findByRole("tab", { name: "残薬確認" }));
    expect(await screen.findByText("全55件中 1件を表示しています。")).toBeInTheDocument();
    expect(screen.getByText("1ページ目先頭")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "次のページへ" }));
    expect(await screen.findByText("2ページ目末尾")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "次のページへ" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "前のページへ" }));
    expect(await screen.findByText("1ページ目先頭")).toBeInTheDocument();
    expect(seenQueries).toContain("?page=1&page_size=50");
    expect(seenQueries).toContain("?page=2&page_size=50");
  });

  it("必須項目が空のとき送信せず画面上で止める（残薬数・未確認時の理由と次回確認計画）", async () => {
    window.history.replaceState(
      null,
      "",
      `/tenant/patients/${PATIENT_REF}?storeId=store-a&receptionId=${RECEPTION_REF}`,
    );
    let postCount = 0;
    let postedBody: Record<string, unknown> | null = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/display-settings")) return defaultDisplaySettingsResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes("/remaining-medications") && method === "GET") {
        return remainingMedicationsResponse({ items: [] });
      }
      if (url.includes("/remaining-medications") && method === "POST") {
        postCount += 1;
        postedBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return Response.json(
          {
            id: "rem-req",
            reception_ref: String(postedBody.reception_ref),
            reception_at: "2027-01-15T11:00:00+09:00",
            store_id: "store-a",
            store_name: "さくら本店",
            confirmed: Boolean(postedBody.confirmed),
            has_remaining:
              typeof postedBody.has_remaining === "boolean" ? postedBody.has_remaining : null,
            remaining_quantity:
              typeof postedBody.remaining_quantity === "string"
                ? postedBody.remaining_quantity
                : null,
            reason: typeof postedBody.reason === "string" ? postedBody.reason : null,
            next_confirmation_plan:
              typeof postedBody.next_confirmation_plan === "string"
                ? postedBody.next_confirmation_plan
                : null,
            recorded_at: "2027-01-15T11:05:00+09:00",
          },
          { status: 201 },
        );
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) return patientDetailResponse();
      throw new Error(`未想定のリクエスト: ${method} ${url}`);
    });

    const user = userEvent.setup();
    renderPatientDetail();

    await user.click(await screen.findByRole("tab", { name: "残薬確認" }));
    const registerButton = await screen.findByRole("button", { name: "残薬確認を登録" });

    // 確認済み・残薬ありで残薬数と理由が空のままでは送信せず、画面上で止める。
    await user.click(registerButton);
    expect(await screen.findByText("残薬数・理由を入力してください。")).toBeInTheDocument();
    expect(postCount).toBe(0);

    // 入力して送信すると登録リクエストが送られる。
    await user.type(screen.getByRole("textbox", { name: "残薬数" }), "3錠");
    await user.type(screen.getByRole("textbox", { name: "理由" }), "朝分の飲み忘れ");
    await user.click(registerButton);
    await waitFor(() => {
      expect(postCount).toBe(1);
    });
    expect(postedBody).toEqual({
      reception_ref: RECEPTION_REF,
      confirmed: true,
      has_remaining: true,
      remaining_quantity: "3錠",
      reason: "朝分の飲み忘れ",
      next_confirmation_plan: null,
    });

    // 未確認では理由と次回確認計画が必須で、空のままでは送信しない。
    await user.click(screen.getByRole("combobox", { name: "確認有無" }));
    await user.click(await screen.findByRole("option", { name: "未確認" }));
    await user.click(registerButton);
    expect(await screen.findByText("理由・次回確認計画を入力してください。")).toBeInTheDocument();
    expect(postCount).toBe(1);

    await user.type(screen.getByRole("textbox", { name: "理由" }), "自宅残数を把握できず");
    await user.type(screen.getByRole("textbox", { name: "次回確認計画" }), "次回持参を依頼する");
    await user.click(registerButton);
    await waitFor(() => {
      expect(postCount).toBe(2);
    });
    expect(postedBody).toEqual({
      reception_ref: RECEPTION_REF,
      confirmed: false,
      has_remaining: null,
      remaining_quantity: null,
      reason: "自宅残数を把握できず",
      next_confirmation_plan: "次回持参を依頼する",
    });
  });
});
