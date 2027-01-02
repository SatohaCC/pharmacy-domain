import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { MedicationHistoryContainer } from "./MedicationHistoryContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/medication-history",
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const tenantAuthUser = {
  id: "user-1",
  email: null,
  login_id: "reader",
  display_name: "薬歴 担当",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: ["tenant_admin"],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

function storeLanding() {
  return Response.json({
    admin_tier: "store_user",
    is_corporation_admin: false,
    recommended_route: "/tenant",
    empty_state_kind: "none",
    stores: [
      {
        id: "store-a",
        name: "さくら本店",
        business_status: "open",
        closed_store_view_enabled: false,
        access_mode: "full",
        is_store_admin: false,
        permissions: [
          "medication_history_read",
          "medication_history_write",
          "medication_history_confirm",
        ],
      },
      {
        id: "store-b",
        name: "さくら支店",
        business_status: "open",
        closed_store_view_enabled: false,
        access_mode: "full",
        is_store_admin: false,
        permissions: ["medication_history_read"],
      },
    ],
  });
}

function emptyDailyEventsResponse() {
  return Response.json({
    target_date: "2027-01-15",
    is_future_date: false,
    total_count: 0,
    page: 1,
    page_size: 50,
    has_next: false,
    items: [],
  });
}

const samplePatient = {
  full_name: "山田 花子",
  full_name_kana: "ヤマダ ハナコ",
  birth_date: "1992-05-01",
  age: 34,
  sex: "female" as const,
  last_visit_date: "2027-01-14",
};

describe("患者氏名検索タブと内部患者ID非露出（MedicationHistoryContainer）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    window.history.replaceState(null, "", window.location.pathname);
  });

  it("AC-01/02/03/04/05: 2文字未満抑止・検索候補表示・50件超過案内・患者選択・patientId非露出・NSIPS取込ができる", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    let searchCalls = 0;
    const nsipsBodies: Record<string, unknown>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLanding();
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) {
        searchCalls += 1;
        return Response.json({
          total_count: 51,
          has_more: true,
          items: [
            {
              patient_id: "internal-secret-patient-999",
              patient: samplePatient,
              latest_event_at: "2027-01-14T11:30:00+09:00",
              latest_store_name: "さくら支店",
            },
          ],
        });
      }
      if (url.includes("/patient-history")) {
        return Response.json({
          allergies: [],
          adverse_reactions: [],
          patient: samplePatient,
          events: [
            {
              id: "ev-b-1",
              store_id: "store-b",
              store_name: "さくら支店",
              event_type_id: "prescription",
              event_type_name: "処方箋受付",
              occurred_at: "2027-01-14T11:30:00+09:00",
              scheduled_at: null,
              version: 2,
              settings: {
                corporation_version: null,
                store_version: null,
                checklist: [],
                nsips_change_policy: "reopen",
              },
              draft: { SOAP: "前回指導内容" },
              author_id: "user-1",
              confirmed_by: null,
              confirmed_at: null,
              progress_status: "draft",
              is_future_scheduled: false,
            },
          ],
        });
      }
      if (url.includes("/nsips-import")) {
        nsipsBodies.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
        return Response.json(
          {
            file_id: "20270115-0001",
            operation: "create",
            status: "applied",
            reception_id: "ev-new",
            patient_id: "internal-secret-patient-999",
            already_applied: false,
            error_text: "",
          },
          { status: 201 },
        );
      }
      return Response.json([]);
    });

    const { container } = render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    // 初期表示は「本日の患者一覧」タブで、旧「患者ID」入力欄は存在しない
    expect(await screen.findByRole("tab", { name: "本日の患者一覧" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.queryByRole("textbox", { name: "患者ID" })).toBeNull();

    // 「患者氏名検索」タブへ切替
    await user.click(screen.getByRole("tab", { name: "患者氏名検索" }));
    const searchPanel = screen.getByRole("tabpanel", { name: "患者氏名検索" });
    const nameInput = within(searchPanel).getByRole("textbox", { name: /患者氏名/ });

    // 2文字未満（空白除去後）は送信を抑止し案内を表示
    await user.type(nameInput, "　山　");
    await user.click(within(searchPanel).getByRole("button", { name: "患者を検索" }));
    expect(await within(searchPanel).findByRole("alert")).toHaveTextContent("2文字以上");
    expect(searchCalls).toBe(0);

    // 2文字以上で検索し、50件超過案内・共通識別項目・直近店舗を表示（内部患者ID非露出）
    await user.clear(nameInput);
    await user.type(nameInput, "山田");
    await user.click(within(searchPanel).getByRole("button", { name: "患者を検索" }));
    expect(await within(searchPanel).findByText(/51件/)).toBeVisible();
    expect(within(searchPanel).getByText(/絞り込んでください/)).toBeVisible();
    expect(within(searchPanel).getByText("山田 花子")).toBeVisible();
    expect(within(searchPanel).getByText("ヤマダ ハナコ")).toBeVisible();
    expect(within(searchPanel).getByText("1992-05-01")).toBeVisible();
    expect(within(searchPanel).getByText("34歳")).toBeVisible();
    expect(within(searchPanel).getByText("女性")).toBeVisible();
    expect(within(searchPanel).getByText(/さくら支店/)).toBeVisible();
    expect(container.innerHTML).not.toContain("internal-secret-patient-999");

    // 患者を選択すると過去薬歴・記録元店舗名を表示し、患者IDなしで架空 NSIPS 取込できる
    await user.click(within(searchPanel).getByRole("button", { name: "選択" }));
    expect(await screen.findByRole("button", { name: /処方箋受付.*さくら支店/ })).toBeVisible();
    expect(container.innerHTML).not.toContain("internal-secret-patient-999");

    const nsipsInput = screen.getByRole("textbox", { name: "架空のNSIPS受付データ" });
    await user.click(nsipsInput);
    await user.paste(
      JSON.stringify({
        file_name: "A_20270115-0001.json",
        patient: {
          insurance_symbol: "1234",
          insurance_number: "567890",
          name: "山田 花子",
          kana: "ヤマダ ハナコ",
          date_of_birth: "1992-05-01",
          sex: "female",
          address: "東京都千代田区千代田1-1",
          local_patient_number: "",
        },
        prescription: {
          institution_name: "サンプル内科クリニック",
          department_name: "内科",
          prescriber_name: "佐藤 花子",
          prescription_date: "2027-01-15",
          dispensing_date: "2027-01-15",
          rp_groups: [
            {
              rp_number: 1,
              dosage_form_code: "1",
              usage_name: "1日3回 毎食後",
              dispensing_quantity: 14,
              drugs: [
                {
                  drug_code: "620000001",
                  drug_name: "アムロジピン錠5mg",
                  dosage: "1錠",
                  days_supply: 14,
                },
              ],
            },
          ],
        },
        billing: { points: [] },
      }),
    );
    await user.click(screen.getByRole("button", { name: "架空の受付を取り込む" }));
    await waitFor(() => expect(nsipsBodies).toHaveLength(1));
    expect(nsipsBodies[0]?.file_name).toBe("A_20270115-0001.json");

    // タブを往復しても入力条件・検索結果が同期保持される
    await user.click(screen.getByRole("tab", { name: "本日の患者一覧" }));
    await user.click(screen.getByRole("tab", { name: "患者氏名検索" }));
    const reopenedPanel = screen.getByRole("tabpanel", { name: "患者氏名検索" });
    expect(within(reopenedPanel).getByRole("textbox", { name: /患者氏名/ })).toHaveValue("山田");
    expect(within(reopenedPanel).getByText("山田 花子")).toBeVisible();
  });

  it("補助条件送信・0件表示・閲覧権限なし店舗除外を確認する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    const postedBodies: Record<string, unknown>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "store_user",
          is_corporation_admin: false,
          recommended_route: "/tenant",
          empty_state_kind: "none",
          stores: [
            {
              id: "store-a",
              name: "さくら本店",
              business_status: "open",
              closed_store_view_enabled: false,
              access_mode: "full",
              is_store_admin: false,
              permissions: ["medication_history_read"],
            },
            {
              id: "store-no-read",
              name: "閲覧不可支店",
              business_status: "open",
              closed_store_view_enabled: false,
              access_mode: "full",
              is_store_admin: false,
              permissions: ["medication_history_write"],
            },
          ],
        });
      }
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) {
        postedBodies.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
        return Response.json({ total_count: 0, has_more: false, items: [] });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    await user.click(await screen.findByRole("tab", { name: "患者氏名検索" }));
    const panel = screen.getByRole("tabpanel", { name: "患者氏名検索" });
    await user.click(within(panel).getByRole("combobox", { name: "検索対象店舗" }));
    expect(screen.queryByRole("option", { name: "閲覧不可支店" })).toBeNull();
    await user.click(screen.getByRole("option", { name: "さくら本店" }));

    const birthInput = within(panel).getByLabelText("生年月日（任意）");
    await user.clear(birthInput);
    await user.type(birthInput, "1992-05-01");
    await user.click(within(panel).getByRole("combobox", { name: "性別（任意）" }));
    await user.click(screen.getByRole("option", { name: "女性" }));
    await user.type(within(panel).getByRole("textbox", { name: /患者氏名/ }), "該当なし");
    await user.click(within(panel).getByRole("button", { name: "患者を検索" }));

    expect(await within(panel).findByText("一致する患者が見つかりませんでした。")).toBeVisible();
    expect(postedBodies[0]).toEqual({
      query: "該当なし",
      birth_date: "1992-05-01",
      sex: "female",
      scope_store_id: "store-a",
    });

    // タブを往復しても補助条件すべてが保持される
    await user.click(screen.getByRole("tab", { name: "本日の患者一覧" }));
    await user.click(screen.getByRole("tab", { name: "患者氏名検索" }));
    const reopened = screen.getByRole("tabpanel", { name: "患者氏名検索" });
    expect(within(reopened).getByLabelText("生年月日（任意）")).toHaveValue("1992-05-01");
    expect(within(reopened).getByRole("combobox", { name: "性別（任意）" })).toHaveTextContent(
      "女性",
    );
    expect(within(reopened).getByRole("combobox", { name: "検索対象店舗" })).toHaveTextContent(
      "さくら本店",
    );
  });
});
