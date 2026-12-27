import { cleanup, render, screen, within } from "@testing-library/react";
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
        permissions: ["medication_history_read", "medication_history_write"],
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

describe("薬品名検索タブ（MedicationHistoryContainer）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    window.history.replaceState(null, "", window.location.pathname);
  });

  it("AC-01/02/03/04: 2文字未満・期間逆転抑止、3区分表示、患者名aria-label、ID非露出、タブ往復保持を確認する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    let searchCalls = 0;
    const patient = {
      full_name: "山田 花子",
      full_name_kana: "ヤマダ ハナコ",
      birth_date: "1992-05-01",
      age: 34,
      sex: "female" as const,
      last_visit_date: "2027-01-14",
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLanding();
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/search/by-drug")) {
        searchCalls += 1;
        return Response.json({
          start_date: "2026-01-15",
          end_date: "2027-01-15",
          total_count: 3,
          page: 1,
          page_size: 50,
          has_next: false,
          items: [
            {
              patient_id: "internal-drug-secret-1",
              event_id: "ev-1",
              store_id: "store-b",
              store_name: "さくら支店",
              match_category: "dispensed",
              matched_medication_name: "ロキソニン錠60mg",
              recorded_date: "2027-01-14",
              recorded_at: "2027-01-14T10:00:00+09:00",
              patient,
            },
            {
              patient_id: "internal-drug-secret-2",
              event_id: null,
              store_id: null,
              store_name: "",
              match_category: "profile_concomitant",
              matched_medication_name: "ロキソニンS",
              recorded_date: "2026-05-01",
              recorded_at: null,
              patient: { ...patient, full_name: "佐藤 太郎", full_name_kana: "サトウ タロウ" },
            },
            {
              patient_id: "internal-drug-secret-1",
              event_id: "ev-2",
              store_id: "store-a",
              store_name: "さくら本店",
              match_category: "note_concomitant_otc",
              matched_medication_name: "ロキソニンパップ",
              recorded_date: "2027-01-10",
              recorded_at: "2027-01-10T10:00:00+09:00",
              patient,
            },
          ],
        });
      }
      if (url.includes("/patient-history")) {
        return Response.json({
          allergies: [],
          adverse_reactions: [],
          patient,
          events: [
            {
              id: "ev-1",
              store_id: "store-b",
              store_name: "さくら支店",
              event_type_id: "prescription",
              event_type_name: "処方箋受付",
              occurred_at: "2027-01-14T10:00:00+09:00",
              scheduled_at: null,
              version: 1,
              settings: {
                corporation_version: null,
                store_version: null,
                checklist: [],
                nsips_change_policy: "reopen",
              },
              draft: { SOAP: "指導内容" },
              author_id: "user-1",
              confirmed_by: null,
              confirmed_at: null,
              progress_status: "draft",
              is_future_scheduled: false,
            },
          ],
        });
      }
      return Response.json([]);
    });

    const { container } = render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    await user.click(await screen.findByRole("tab", { name: "薬品名検索" }));
    const panel = screen.getByRole("tabpanel", { name: "薬品名検索" });
    const drugInput = within(panel).getByRole("textbox", { name: /薬品名/ });
    const startInput = within(panel).getByLabelText("開始日");
    const endInput = within(panel).getByLabelText("終了日");

    // 2文字未満は抑止
    await user.type(drugInput, "薬");
    await user.click(within(panel).getByRole("button", { name: "薬品名で検索" }));
    expect(await within(panel).findByRole("alert")).toHaveTextContent("2文字以上");
    expect(searchCalls).toBe(0);

    // 開始日 > 終了日は抑止
    await user.clear(drugInput);
    await user.type(drugInput, "ロキソニン");
    await user.clear(startInput);
    await user.type(startInput, "2027-01-20");
    await user.clear(endInput);
    await user.type(endInput, "2027-01-10");
    await user.click(within(panel).getByRole("button", { name: "薬品名で検索" }));
    expect(await within(panel).findByRole("alert")).toHaveTextContent("開始日");
    expect(searchCalls).toBe(0);

    // 正常検索で3区分・該当薬品名・店舗名・患者名付きaria-label・ID非露出
    await user.clear(startInput);
    await user.type(startInput, "2026-01-15");
    await user.clear(endInput);
    await user.type(endInput, "2027-01-15");
    await user.click(within(panel).getByRole("button", { name: "薬品名で検索" }));
    expect(await within(panel).findByText("ロキソニン錠60mg")).toBeVisible();
    expect(within(panel).getByText("処方・調剤")).toBeVisible();
    expect(within(panel).getByText("頭書き併用薬")).toBeVisible();
    expect(within(panel).getByText("薬歴内併用薬・OTC")).toBeVisible();
    expect(within(panel).getByText("さくら支店")).toBeVisible();
    expect(within(panel).getByText("2027/01/14 10:00")).toBeVisible();
    expect(container.innerHTML).not.toContain("internal-drug-secret-1");
    expect(container.innerHTML).not.toContain("internal-drug-secret-2");

    // タブ往復でも入力条件と結果が維持される
    await user.click(screen.getByRole("tab", { name: "本日の患者一覧" }));
    await user.click(screen.getByRole("tab", { name: "薬品名検索" }));
    const reopened = screen.getByRole("tabpanel", { name: "薬品名検索" });
    expect(within(reopened).getByRole("textbox", { name: /薬品名/ })).toHaveValue("ロキソニン");
    expect(within(reopened).getByText("ロキソニン錠60mg")).toBeVisible();

    // 選択ボタンに患者名と区分が含まれる
    await user.click(
      within(reopened).getByRole("button", { name: /山田 花子.*処方・調剤.*薬歴を開く/ }),
    );
    expect(await screen.findByRole("button", { name: /処方箋受付.*さくら支店/ })).toBeVisible();
  });

  it("0件表示・ページング操作・片項目変更で他項目バリデーションエラーを消さないことを確認する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    const requestedPages: number[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLanding();
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/search/by-drug")) {
        const body = JSON.parse(String(init?.body ?? "{}")) as { query?: string; page?: number };
        if (body.query === "該当なし薬") {
          return Response.json({
            start_date: "2026-01-15",
            end_date: "2027-01-15",
            total_count: 0,
            page: 1,
            page_size: 50,
            has_next: false,
            items: [],
          });
        }
        const page = body.page ?? 1;
        requestedPages.push(page);
        return Response.json({
          start_date: "2026-01-15",
          end_date: "2027-01-15",
          total_count: 51,
          page,
          page_size: 50,
          has_next: page === 1,
          items: [
            {
              patient_id: `p-page-${page}`,
              event_id: `ev-page-${page}`,
              store_id: "store-a",
              store_name: "さくら本店",
              match_category: "dispensed",
              matched_medication_name: `ページ${page}薬品`,
              recorded_date: "2027-01-14",
              recorded_at: "2027-01-14T10:00:00+09:00",
              patient: {
                full_name: `患者 ${page}`,
                full_name_kana: "カンジャ",
                birth_date: "1990-01-01",
                age: 37,
                sex: "male",
                last_visit_date: "2027-01-14",
              },
            },
          ],
        });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    await user.click(await screen.findByRole("tab", { name: "薬品名検索" }));
    const panel = screen.getByRole("tabpanel", { name: "薬品名検索" });
    const drugInput = within(panel).getByRole("textbox", { name: /薬品名/ });
    const startInput = within(panel).getByLabelText("開始日");
    const endInput = within(panel).getByLabelText("終了日");

    // 期間逆転エラー表示中に薬品名を変更しても、期間逆転エラーが消えないこと
    await user.type(drugInput, "テスト薬");
    await user.clear(startInput);
    await user.type(startInput, "2027-01-20");
    await user.clear(endInput);
    await user.type(endInput, "2027-01-10");
    await user.click(within(panel).getByRole("button", { name: "薬品名で検索" }));
    expect(await within(panel).findByRole("alert")).toHaveTextContent("開始日");
    await user.type(drugInput, "追加");
    expect(within(panel).getByRole("alert")).toHaveTextContent("開始日");

    // 0件表示
    await user.clear(startInput);
    await user.type(startInput, "2026-01-15");
    await user.clear(endInput);
    await user.type(endInput, "2027-01-15");
    await user.clear(drugInput);
    await user.type(drugInput, "該当なし薬");
    await user.click(within(panel).getByRole("button", { name: "薬品名で検索" }));
    expect(
      await within(panel).findByText("該当する患者・薬歴が見つかりませんでした。"),
    ).toBeVisible();

    // ページング操作（次へ → 前へ）
    await user.clear(drugInput);
    await user.type(drugInput, "ページング");
    await user.click(within(panel).getByRole("button", { name: "薬品名で検索" }));
    expect(await within(panel).findByText("ページ1薬品")).toBeVisible();
    await user.click(within(panel).getByRole("button", { name: "次へ" }));
    expect(await within(panel).findByText("ページ2薬品")).toBeVisible();
    await user.click(within(panel).getByRole("button", { name: "前へ" }));
    expect(await within(panel).findByText("ページ1薬品")).toBeVisible();
    expect(requestedPages).toEqual([1, 2, 1]);
  });
});
