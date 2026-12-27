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

function storeLanding(accessMode: "full" | "read_only" = "full") {
  return Response.json({
    admin_tier: "store_user",
    is_corporation_admin: false,
    recommended_route: "/tenant",
    empty_state_kind: "none",
    stores: [
      {
        id: "store-a",
        name: "さくら本店",
        business_status: accessMode === "full" ? "open" : "closed",
        closed_store_view_enabled: accessMode === "read_only",
        access_mode: accessMode,
        is_store_admin: false,
        permissions:
          accessMode === "full"
            ? ["medication_history_read", "medication_history_write", "medication_history_confirm"]
            : ["medication_history_read"],
      },
    ],
  });
}

const sampleDailyItems = [
  {
    event_id: "ev-1",
    patient_id: "internal-patient-secret-01",
    store_id: "store-a",
    store_name: "さくら本店",
    event_type_id: "prescription",
    event_type_name: "処方箋受付",
    reference_at: "2026-12-27T10:30:00+09:00",
    reference_time_kind: "occurred",
    created_at: "2026-12-27T01:30:00+00:00",
    progress_status: "draft",
    is_future_scheduled: false,
    has_previous_precaution: true,
    patient: {
      full_name: "山田 太郎",
      full_name_kana: "ヤマダ タロウ",
      birth_date: "1990-05-10",
      age: 36,
      sex: "male",
      last_visit_date: "2026-12-27",
    },
  },
  {
    event_id: "ev-2",
    patient_id: "internal-patient-secret-01",
    store_id: "store-a",
    store_name: "さくら本店",
    event_type_id: "follow_up",
    event_type_name: "フォローアップ",
    reference_at: "2026-12-27T09:15:00+09:00",
    reference_time_kind: "scheduled",
    created_at: "2026-12-27T00:15:00+00:00",
    progress_status: "unstarted",
    is_future_scheduled: false,
    has_previous_precaution: false,
    patient: {
      full_name: "山田 太郎",
      full_name_kana: "ヤマダ タロウ",
      birth_date: "1990-05-10",
      age: 36,
      sex: "male",
      last_visit_date: "2026-12-27",
    },
  },
];

describe("本日の患者一覧（MedicationHistoryContainer 初期表示）", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    window.history.replaceState(null, "", window.location.pathname);
  });

  it("AC-01/03/04: 初期表示で1行1イベント・共通識別項目を表示し内部患者IDを露出しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLanding();
      if (url.includes("/daily-events")) {
        return Response.json({
          target_date: "2026-12-27",
          is_future_date: false,
          total_count: 2,
          page: 1,
          page_size: 50,
          has_next: false,
          items: sampleDailyItems,
        });
      }
      if (url.includes("/patient-history")) {
        return Response.json({
          allergies: [],
          adverse_reactions: [],
          patient: sampleDailyItems[0]?.patient,
          events: [
            {
              id: "ev-1",
              store_id: "store-a",
              store_name: "さくら本店",
              event_type_id: "prescription",
              event_type_name: "処方箋受付",
              occurred_at: "2026-12-27T10:30:00+09:00",
              scheduled_at: null,
              version: 2,
              settings: {
                corporation_version: null,
                store_version: null,
                checklist: [],
                nsips_change_policy: "reopen",
              },
              draft: { SOAP: "経過良好" },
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

    expect(await screen.findByRole("heading", { name: "本日の患者一覧" })).toBeVisible();
    expect(await screen.findByText("2件")).toBeVisible();
    expect(screen.getAllByText(/山田 太郎/)).toHaveLength(2);
    expect(screen.getAllByText(/ヤマダ タロウ/)).toHaveLength(2);
    expect(screen.getAllByText(/1990-05-10/)).toHaveLength(2);
    expect(screen.getAllByText(/36歳/)).toHaveLength(2);
    expect(screen.getAllByText(/男性/)).toHaveLength(2);
    expect(screen.getAllByText(/2026-12-27/)).toBeTruthy();
    expect(screen.getByText(/下書き中/)).toBeVisible();
    expect(screen.getByText(/未記載/)).toBeVisible();
    expect(container.innerHTML).not.toContain("internal-patient-secret-01");

    await user.click(screen.getAllByRole("button", { name: /薬歴を開く/ })[0] as HTMLElement);
    expect(await screen.findByRole("textbox", { name: "記載内容" })).toHaveValue("経過良好");
    expect(container.innerHTML).not.toContain("internal-patient-secret-01");
  });

  it("AC-05: 0件時は特段の追加案内を出さず0件と表示する", async () => {
    window.history.replaceState(null, "", "?storeId=store-a");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLanding();
      if (url.includes("/daily-events")) {
        return Response.json({
          target_date: "2026-12-27",
          is_future_date: false,
          total_count: 0,
          page: 1,
          page_size: 50,
          has_next: false,
          items: [],
        });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    const panel = await screen.findByRole("region", { name: "本日の患者一覧" });
    expect(await within(panel).findByText("0件")).toBeVisible();
    expect(
      within(panel).queryByText(/対象患者がいません|該当する患者|表示できる薬歴がありません/),
    ).toBeNull();
  });

  it("AC-06: 未来日切替と進捗絞込で再取得し、未来予定イベントでは記載・確定を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    const requestedUrls: string[] = [];
    const futureItem = {
      ...sampleDailyItems[1],
      event_id: "ev-future",
      reference_at: "2099-01-01T10:00:00+09:00",
      is_future_scheduled: true,
    };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.includes("/daily-events")) {
        requestedUrls.push(url);
        const isFuture = url.includes("target_date=2099-01-01");
        return Response.json({
          target_date: isFuture ? "2099-01-01" : "2026-12-27",
          is_future_date: isFuture,
          total_count: 1,
          page: 1,
          page_size: 50,
          has_next: false,
          items: [isFuture ? futureItem : sampleDailyItems[0]],
        });
      }
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLanding();
      if (url.includes("/patient-history")) {
        return Response.json({
          allergies: [],
          adverse_reactions: [],
          patient: futureItem.patient,
          events: [
            {
              id: "ev-future",
              store_id: "store-a",
              store_name: "さくら本店",
              event_type_id: "follow_up",
              event_type_name: "フォローアップ",
              occurred_at: "2099-01-01T10:00:00+09:00",
              scheduled_at: "2099-01-01T10:00:00+09:00",
              version: 1,
              settings: {
                corporation_version: null,
                store_version: null,
                checklist: [],
                nsips_change_policy: "reopen",
              },
              draft: null,
              author_id: null,
              confirmed_by: null,
              confirmed_at: null,
              progress_status: "unstarted",
              is_future_scheduled: true,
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

    const dateInput = await screen.findByLabelText("対象日");
    await user.clear(dateInput);
    await user.type(dateInput, "2099-01-01");
    await waitFor(() =>
      expect(requestedUrls.some((url) => url.includes("target_date=2099-01-01"))).toBe(true),
    );
    expect(await screen.findByText(/未来日の予定イベントのみ表示/)).toBeVisible();

    await user.click(await screen.findByRole("button", { name: /薬歴を開く/ }));
    expect(await screen.findByText(/未来予定のイベント/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "下書きを保存" })).toBeNull();
    expect(screen.queryByRole("button", { name: "確定する" })).toBeNull();

    await user.click(screen.getByRole("combobox", { name: "記載進捗" }));
    await user.click(await screen.findByRole("option", { name: "未記載" }));
    await waitFor(() =>
      expect(requestedUrls.some((url) => url.includes("progress=unstarted"))).toBe(true),
    );
  });

  it("AC-07: 閲覧専用店舗でも本日の患者一覧は参照できるが記載・確定はできない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLanding("read_only");
      if (url.includes("/daily-events")) {
        return Response.json({
          target_date: "2026-12-27",
          is_future_date: false,
          total_count: 1,
          page: 1,
          page_size: 50,
          has_next: false,
          items: [sampleDailyItems[0]],
        });
      }
      if (url.includes("/patient-history")) {
        return Response.json({
          allergies: [],
          adverse_reactions: [],
          patient: sampleDailyItems[0]?.patient,
          events: [
            {
              id: "ev-1",
              store_id: "store-a",
              store_name: "さくら本店",
              event_type_id: "prescription",
              event_type_name: "処方箋受付",
              occurred_at: "2026-12-27T10:30:00+09:00",
              scheduled_at: null,
              version: 2,
              settings: {
                corporation_version: null,
                store_version: null,
                checklist: [],
                nsips_change_policy: "reopen",
              },
              draft: { SOAP: "閲覧のみ" },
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

    render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    expect(await screen.findByText("1件")).toBeVisible();
    await user.click(await screen.findByRole("button", { name: /薬歴を開く/ }));
    expect(await screen.findByText("閲覧のみ")).toBeVisible();
    expect(screen.queryByRole("button", { name: "下書きを保存" })).toBeNull();
    expect(screen.queryByRole("button", { name: "確定する" })).toBeNull();
  });
});
