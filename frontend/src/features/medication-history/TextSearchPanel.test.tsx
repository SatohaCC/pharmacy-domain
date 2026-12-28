import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { MedicationHistoryContainer } from "./MedicationHistoryContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/tenant/medication-history",
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.history.replaceState(null, "", window.location.pathname);
});

it("本文検索の入力エラー、サーバーエラー、結果、ページ操作とタブ往復を扱う", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "?storeId=store-a");
  const patient = {
    full_name: "山田 花子",
    full_name_kana: "ヤマダ ハナコ",
    birth_date: "1992-05-01",
    age: 34,
    sex: "female",
    last_visit_date: "2027-01-14",
  };
  let searchCalls = 0;
  const requestedEventTypes: (string | null | undefined)[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (url.endsWith("/api/auth/me")) {
      return Response.json({
        id: "user-1",
        email: null,
        login_id: "reader",
        display_name: "薬歴 担当",
        affiliation_type: "tenant",
        tenant_id: "corp-a",
        roles: ["tenant_admin"],
        status: "active",
        must_change_password: false,
        created_at: "2026-12-01T00:00:00Z",
        updated_at: "2026-12-01T00:00:00Z",
      });
    }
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
        ],
      });
    }
    if (url.includes("/daily-events")) {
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
    if (url.includes("/event-types")) {
      return Response.json([
        { id: "prescription", name: "処方箋受付", custom: false, active: true },
        { id: "custom-active", name: "栄養相談", custom: true, active: true },
        { id: "custom-stopped", name: "旧独自相談", custom: true, active: false },
      ]);
    }
    if (url.includes("/search/by-text")) {
      searchCalls += 1;
      const request = JSON.parse(String(init?.body)) as {
        query: string;
        page: number;
        event_type_id?: string | null;
      };
      requestedEventTypes.push(request.event_type_id);
      if (request.query.startsWith('"')) {
        return Response.json(
          { code: "INVALID_SEARCH_QUERY", detail: "引用符を閉じてください。" },
          { status: 422 },
        );
      }
      const items =
        request.query === "該当なし"
          ? []
          : (request.page === 1 ? ["draft", "confirmed", "reopen_pending"] : ["confirmed"]).map(
              (status) => ({
                patient_id: "patient-id-secret",
                event_id: `event-id-secret-${status}`,
                store_id: "store-id-secret",
                store_name: "さくら支店",
                event_type_id: "prescription",
                event_type_name: "処方箋受付",
                record_status: status,
                recorded_at: "2027-01-14T01:00:00Z",
                recorded_date: "2027-01-14",
                matched_item: "SOAP",
                excerpt: "<b>服薬確認</b>",
                patient,
              }),
            );
      return Response.json({
        total_count: items.length ? 51 : 0,
        page: request.page,
        page_size: 50,
        has_next: items.length > 0 && request.page === 1,
        items,
      });
    }
    return Response.json([]);
  });

  const { container } = render(
    <QueryProvider>
      <MedicationHistoryContainer />
    </QueryProvider>,
  );
  const tabName = "本文キーワード検索";
  await user.click(await screen.findByRole("tab", { name: tabName }));
  const panel = within(screen.getByRole("tabpanel", { name: tabName }));
  const query = panel.getByRole("textbox", { name: "本文キーワード" });
  const start = panel.getByLabelText("開始日");
  const end = panel.getByLabelText("終了日");
  const submit = panel.getByRole("button", { name: "本文で検索" });
  await user.click(submit);
  expect(panel.getByRole("alert")).toHaveTextContent("本文キーワード");
  await user.type(start, "2027-01-20");
  expect(panel.getByRole("alert")).toHaveTextContent("本文キーワード");
  await user.type(end, "2027-01-10");
  await user.type(query, "服薬確認");
  await user.click(submit);
  expect(panel.getByRole("alert")).toHaveTextContent("開始日");
  await user.type(query, "あり");
  expect(panel.getByRole("alert")).toHaveTextContent("開始日");
  expect(searchCalls).toBe(0);

  await user.clear(start);
  await user.clear(query);
  await user.type(query, '"服薬確認');
  await user.click(submit);
  expect(await panel.findByRole("alert")).toHaveTextContent("引用符を閉じてください。");

  await user.clear(query);
  await user.type(query, "服薬確認");
  await user.click(submit);
  expect(await panel.findByText("下書き")).toBeVisible();
  expect(panel.getByText("確定済")).toBeVisible();
  expect(panel.getByText("差分確認待ち")).toBeVisible();
  expect(panel.getAllByText("<b>服薬確認</b>")).toHaveLength(3);
  expect(panel.getAllByText("2027/01/14 10:00")).toHaveLength(3);
  expect(panel.getAllByRole("button", { name: /山田 花子.*処方箋受付.*薬歴を開く/ })).toHaveLength(
    3,
  );
  expect(container.innerHTML).not.toMatch(/patient-id-secret|event-id-secret|store-id-secret/);

  await user.click(panel.getByRole("button", { name: "次へ" }));
  expect(await panel.findByText("2ページ")).toBeVisible();
  expect(panel.getByRole("button", { name: "次へ" })).toBeDisabled();
  await user.click(screen.getByRole("tab", { name: "本日の患者一覧" }));
  await user.click(screen.getByRole("tab", { name: tabName }));
  const restored = within(screen.getByRole("tabpanel", { name: tabName }));
  expect(restored.getByRole("textbox", { name: "本文キーワード" })).toHaveValue("服薬確認");
  expect(restored.getByText("2ページ")).toBeVisible();

  const restoredQuery = restored.getByRole("textbox", { name: "本文キーワード" });
  await user.clear(restoredQuery);
  await user.type(restoredQuery, "該当なし");
  await user.click(restored.getByRole("button", { name: "本文で検索" }));
  expect(await restored.findByText("該当する薬歴が見つかりませんでした。")).toBeVisible();

  // 法人独自イベント種別（停止済み含む）を選択して検索条件へ反映できる
  await user.click(restored.getByRole("combobox", { name: "記載種別" }));
  expect(await screen.findByRole("option", { name: "栄養相談" })).toBeVisible();
  await user.click(screen.getByRole("option", { name: "旧独自相談（停止済み）" }));
  await user.click(restored.getByRole("button", { name: "本文で検索" }));
  expect(requestedEventTypes.at(-1)).toBe("custom-stopped");
});
