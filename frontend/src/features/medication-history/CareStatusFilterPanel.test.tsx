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

it("別タブで条件をAND送信し、区分とページを表示してタブ往復後も保持する", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "?storeId=store-a");
  const patient = {
    full_name: "区分 花子",
    full_name_kana: "クブン ハナコ",
    birth_date: "1992-05-01",
    age: 34,
    sex: "female",
    last_visit_date: "2027-01-14",
  };
  const requests: unknown[] = [];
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
    if (url.endsWith("/stores/store-a/patients/filter-by-status")) {
      const request = JSON.parse(String(init?.body)) as { statuses: string[]; page: number };
      requests.push(request);
      const isEmpty = request.statuses.includes("primary_pharmacist_consent");
      const items = isEmpty
        ? []
        : [
            {
              patient_id: "patient-secret",
              patient,
              matched_statuses: [
                "unconfirmed_today",
                "specific_management_target",
                "follow_up_today",
              ],
              representative_event_id: "event-secret",
              latest_event_at: "2027-01-14T01:00:00Z",
              latest_store_name: "さくら本店",
            },
          ];
      return Response.json({
        total_count: isEmpty ? 0 : 51,
        page: request.page,
        page_size: 50,
        has_next: !isEmpty && request.page === 1,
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
  const tabName = "業務条件・患者区分抽出";
  const todayTab = await screen.findByRole("tab", { name: "本日の患者一覧" });
  expect(screen.queryByRole("checkbox", { name: "本日未確定" })).not.toBeInTheDocument();
  const filterTab = screen.getByRole("tab", { name: tabName });
  await user.click(filterTab);
  const getPanel = () => within(screen.getByRole("tabpanel", { name: tabName }));
  const panel = getPanel();

  expect(panel.getAllByRole("checkbox")).toHaveLength(5);
  for (const label of [
    "本日未確定",
    "継続的留意点あり",
    "本日フォロー予定",
    "かかりつけ同意中",
    "特定管理指導対象",
  ]) {
    expect(panel.getByRole("checkbox", { name: label })).not.toBeChecked();
  }
  await user.click(panel.getByRole("button", { name: "条件で抽出" }));
  expect(panel.getByRole("alert")).toHaveTextContent("条件を1つ以上選択してください。");
  expect(requests).toHaveLength(0);
  await user.click(todayTab);
  await user.click(filterTab);
  expect(getPanel().getByRole("alert")).toHaveTextContent("条件を1つ以上選択してください。");

  await user.click(getPanel().getByRole("checkbox", { name: "本日未確定" }));
  await user.click(getPanel().getByRole("checkbox", { name: "特定管理指導対象" }));
  await user.click(getPanel().getByRole("button", { name: "条件で抽出" }));

  const open = await getPanel().findByRole("button", { name: "区分 花子の薬歴を開く" });
  const row = open.closest("tr");
  expect(row).toHaveTextContent("本日未確定");
  expect(row).toHaveTextContent("特定管理指導対象");
  expect(row).toHaveTextContent("本日フォロー予定");
  expect(row).toHaveTextContent("2027/01/14 10:00");
  expect(container.innerHTML).not.toMatch(/patient-secret|event-secret/);
  expect(requests[0]).toMatchObject({
    statuses: ["unconfirmed_today", "specific_management_target"],
    page: 1,
  });

  await user.click(getPanel().getByRole("button", { name: "次へ" }));
  expect(await getPanel().findByText("2ページ")).toBeVisible();
  await user.click(todayTab);
  await user.click(filterTab);
  expect(getPanel().getByRole("checkbox", { name: "本日未確定" })).toBeChecked();
  expect(getPanel().getByRole("checkbox", { name: "特定管理指導対象" })).toBeChecked();
  expect(getPanel().getByText("2ページ")).toBeVisible();
  await user.click(getPanel().getByRole("button", { name: "前へ" }));
  expect(await getPanel().findByText("1ページ")).toBeVisible();

  await user.click(getPanel().getByRole("checkbox", { name: "かかりつけ同意中" }));
  await user.click(getPanel().getByRole("button", { name: "条件で抽出" }));
  expect(await getPanel().findByText("条件に一致する患者が見つかりませんでした。")).toBeVisible();
});
