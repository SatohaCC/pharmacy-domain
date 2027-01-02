import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PatientDirectoryContainer } from "@/features/medication-history/PatientDirectoryContainer";
import { PatientDetailContainer } from "@/features/medication-history/patient-detail/PatientDetailContainer";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { TenantConsoleShell } from "./TenantConsoleShell";
import { TenantManageStoreDetailContainer } from "./TenantManageStoreDetailContainer";
import { TenantManageStoresContainer } from "./TenantManageStoresContainer";
import { TenantStoreCards } from "./TenantStoreCards";

const pushMock = vi.fn();
const replaceMock = vi.fn();
let currentPathname = "/tenant/patients";
let currentSearch = "storeId=store-a";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
  usePathname: () => currentPathname,
  useSearchParams: () => new URLSearchParams(currentSearch),
}));

const authUser = {
  id: "user-pharmacist-1",
  email: null,
  login_id: "pharmacist1",
  display_name: "担当 薬剤師",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: [],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

const storeA = {
  id: "store-a",
  name: "さくら本店",
  business_status: "open" as const,
  closed_store_view_enabled: false,
  access_mode: "full" as const,
  is_store_admin: false,
  permissions: [
    "medication_history_read" as const,
    "medication_history_write" as const,
    "medication_history_confirm" as const,
  ],
};

const storeB = {
  id: "store-b",
  name: "さくら支店",
  business_status: "open" as const,
  closed_store_view_enabled: false,
  access_mode: "full" as const,
  is_store_admin: false,
  permissions: ["medication_history_read" as const, "medication_history_write" as const],
};

const landingData = {
  admin_tier: "store_user" as const,
  is_corporation_admin: false,
  is_corporation_viewer: false,
  recommended_route: "/tenant",
  empty_state_kind: "none" as const,
  stores: [storeA, storeB],
};

const PATIENTS = [1, 2, 3, 4, 5, 6].map((n) => ({
  id: `internal-patient-${n}`,
  ref: `pat_00000000000${n}`,
  name: `患者 ${n}`,
  kana: `カンジャ ${n}`,
  eventId: `event-${n}`,
  eventRef: `cev_00000000000${n}`,
}));

function patientAt(index: number) {
  const patient = PATIENTS[index];
  if (!patient) throw new Error(`テスト患者データが見つかりません: index=${index}`);
  return patient;
}

function makeDetail(p: (typeof PATIENTS)[number], storeId = "store-a") {
  const event = {
    id: p.eventId,
    public_ref: p.eventRef,
    store_id: storeId,
    store_name: storeId === "store-a" ? "さくら本店" : "さくら支店",
    event_type_id: "prescription",
    event_type_name: "処方箋受付",
    occurred_at: "2027-01-15T10:00:00+09:00",
    version: 1,
    settings: {
      corporation_version: null,
      store_version: null,
      checklist: ["SOAP"],
      nsips_change_policy: "reopen",
    },
    draft: { SOAP: `保存済み本文-${p.name}` },
    author_id: authUser.id,
    confirmed_by: null,
    confirmed_at: null,
    draft_on_behalf_of_user_id: null,
    nsips_receipt_version: null,
    reopen_pending: false,
    nsips_change_visible: false,
    scheduled_at: null,
    progress_status: "draft",
    is_future_scheduled: false,
    dispensed_medications: [],
    clinical_profile_snapshot: null,
    effective_entries: { SOAP: `保存済み本文-${p.name}` },
    has_confirmed_revisions: false,
  };
  return {
    profile: {
      public_ref: p.ref,
      full_name: p.name,
      full_name_kana: p.kana,
      birth_date: "1990-01-15",
      age: 37,
      sex: "male",
      last_visit_date: "2027-01-15",
      height_cm: "170",
      weight_kg: "65",
      address: "東京都",
      phone: "03-0000-0000",
      allergies: [],
      adverse_reactions: [],
      concomitant_medications: [],
      has_ongoing_precaution: false,
      version: 1,
    },
    latest_event_ref: p.eventRef,
    selected_event: event,
    is_viewing_past_reception: false,
    events: [event],
    total_count: 1,
    page: 1,
    page_size: 50,
    has_next: false,
    history_order: "newest_first",
  };
}

function makeListResponse() {
  return {
    total_count: PATIENTS.length,
    page: 1,
    page_size: 50,
    has_next: false,
    max_limit_reached: false,
    items: PATIENTS.map((p) => ({
      patient_id: p.id,
      patient: {
        full_name: p.name,
        full_name_kana: p.kana,
        birth_date: "1990-01-15",
        age: 37,
        sex: "male",
        last_visit_date: "2027-01-15",
        public_ref: p.ref,
      },
      last_event_at: "2027-01-15T01:00:00Z",
      previous_event_at: null,
      own_store_record_count: 1,
      has_unfinalized_entry: true,
      has_allergy_info: false,
      has_remaining_medication_note: false,
      has_ongoing_precaution: false,
    })),
  };
}

function setupShellFetch(options?: {
  draftHandler?: (url: string, init?: RequestInit) => Response | Promise<Response>;
  logoutHandler?: () => Response | Promise<Response>;
}) {
  const draftCalls: Array<{ url: string; body: Record<string, unknown> }> = [];
  let logoutCalls = 0;

  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = (init?.method ?? "GET").toUpperCase();

    if (url.endsWith("/api/auth/me")) return Response.json(authUser);
    if (url.endsWith("/api/auth/refresh")) {
      return new Response(JSON.stringify({ detail: "unauthorized" }), { status: 401 });
    }
    if (url.endsWith("/api/auth/logout") && method === "POST") {
      logoutCalls += 1;
      return options?.logoutHandler ? options.logoutHandler() : new Response(null, { status: 204 });
    }
    if (url.endsWith("/api/tenant/stores")) return Response.json(landingData);
    if (url.endsWith("/api/tenant/access/me")) {
      return Response.json({
        user_id: authUser.id,
        staff_id: "staff-1",
        login_id: authUser.login_id,
        family_name: "担当",
        given_name: "薬剤師",
        active: true,
        admin_tier: "store_user",
        is_corporation_admin: false,
        managed_store_ids: [],
        managed_stores: [],
        job_title_id: null,
        job_title_name: null,
        permissions: [],
      });
    }
    if (url.includes("/display-settings")) {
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
        masters: { lab_items: [], questionnaire_items: [], current_entry_fields: [] },
      });
    }
    if (url.includes("/event-types")) {
      return Response.json([
        { id: "prescription", name: "処方箋受付", custom: false, active: true },
      ]);
    }
    if (url.endsWith("/api/tenant/medication-history/patients/list")) {
      return Response.json(makeListResponse());
    }
    if (url.includes("/draft") && method === "PUT") {
      draftCalls.push({
        url,
        body: JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>,
      });
      if (options?.draftHandler) return options.draftHandler(url, init);
      const id = url.match(/\/events\/([^/]+)\/draft/)?.[1] ?? "event-1";
      return Response.json({ id, version: 2 });
    }
    for (const p of PATIENTS) {
      if (url.includes(`/patients/${p.ref}`)) {
        return Response.json(makeDetail(p, "store-a"));
      }
    }
    return Response.json({});
  });

  return {
    draftCalls,
    getLogoutCalls: () => logoutCalls,
  };
}

function Harness({
  view,
  patientRef,
  storeId,
}: {
  view: "list" | "detail" | "stores" | "manageStores" | "manageStoreDetail";
  patientRef?: string;
  storeId?: string;
}) {
  return (
    <QueryProvider>
      <TenantConsoleShell>
        {view === "list" ? (
          <PatientDirectoryContainer mode="list" />
        ) : view === "detail" && patientRef ? (
          <PatientDetailContainer patientRef={patientRef} />
        ) : view === "manageStores" ? (
          <TenantManageStoresContainer />
        ) : view === "manageStoreDetail" && storeId ? (
          <TenantManageStoreDetailContainer storeId={storeId} />
        ) : (
          <TenantStoreCards stores={[storeA, storeB]} />
        )}
      </TenantConsoleShell>
    </QueryProvider>
  );
}

function navigateTo(
  rerender: (ui: React.ReactElement) => void,
  view: "list" | "detail" | "stores" | "manageStores" | "manageStoreDetail",
  pathname: string,
  search: string,
  patientRef?: string,
  storeId?: string,
) {
  currentPathname = pathname;
  currentSearch = search;
  const querySuffix = search ? `?${search}` : "";
  window.history.replaceState(null, "", `${pathname}${querySuffix}`);
  rerender(<Harness view={view} patientRef={patientRef} storeId={storeId} />);
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  pushMock.mockReset();
  replaceMock.mockReset();
  currentPathname = "/tenant/patients";
  currentSearch = "storeId=store-a";
  localStorage.clear();
  sessionStorage.clear();
});

describe("TenantConsoleShell 患者詳細タブ管理", () => {
  it("AC-02 / AC-05 / AC-06: 重複防止・最大5件・6人目拒否・コンパクトヘッダー・広い業務領域・ストレージ非保存・再マウント非復元を確認する", async () => {
    const user = userEvent.setup();
    setupShellFetch();
    currentPathname = "/tenant/stores/store-a";
    currentSearch = "";
    const view = render(<Harness view="stores" />);
    // まず店舗Aを選ぶ。
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    // 一覧でヘッダーがコンパクトになる。
    navigateTo(view.rerender, "list", "/tenant/patients", "storeId=store-a");
    expect(await screen.findByRole("banner")).toHaveAttribute("data-header-density", "compact");

    // 患者1〜5を開く。6人目は拒否される。
    for (let i = 0; i < 5; i++) {
      const patient = patientAt(i);
      const row = await screen.findByRole("row", { name: new RegExp(patient.name) });
      await user.click(within(row).getByRole("button", { name: patient.name }));
    }
    const tabNav = await screen.findByRole("navigation", { name: "患者詳細タブ" });
    expect(
      within(screen.getByRole("banner")).getByRole("navigation", { name: "患者詳細タブ" }),
    ).toBeVisible();
    expect(within(tabNav).getAllByRole("listitem")).toHaveLength(5);
    expect(within(tabNav).queryByText(/開いている患者:/)).toBeNull();
    expect(tabNav.innerHTML).not.toContain("internal-patient-");

    // 同一患者の再選択は重複タブを作らない。
    const row1 = screen.getByRole("row", { name: /患者 1/ });
    await user.click(within(row1).getByRole("button", { name: "患者 1" }));
    expect(within(tabNav).getAllByRole("listitem")).toHaveLength(5);

    // 6人目は上限案内を表示して開かない。
    pushMock.mockReset();
    const row6 = screen.getByRole("row", { name: /患者 6/ });
    await user.click(within(row6).getByRole("button", { name: "患者 6" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/5人/);
    expect(pushMock).not.toHaveBeenCalled();

    // 患者詳細ルートでは広い業務領域が適用される。
    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );
    expect(await screen.findByRole("banner")).toHaveAttribute("data-header-density", "compact");
    expect(screen.getByRole("main")).toHaveAttribute("data-workspace-density", "wide");

    // 6人目の直接 URL アクセスも拒否する。
    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(5).ref}`,
      "storeId=store-a",
      patientAt(5).ref,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(/5人/);
    expect(screen.queryByRole("region", { name: "患者プロフィール" })).toBeNull();

    // ストレージにタブ状態は保存されず（既存の1回限り患者選択キーのみ）、再マウント（再読込相当）で復元されない。
    expect(localStorage.length).toBe(0);
    expect(
      Object.keys(sessionStorage).filter(
        (key) => key !== "pharmacy.medicationHistory.selectedPatient",
      ),
    ).toEqual([]);
    view.unmount();
    navigateTo(() => {}, "list", "/tenant/patients", "storeId=store-a");
    render(<Harness view="list" />);
    await screen.findByRole("banner");
    expect(screen.queryByRole("navigation", { name: "患者詳細タブ" })).toBeNull();
  });

  it("AC-02 / AC-05: 未保存下書きはタブ切替で保持され、beforeunload が有効になり、個別閉じ確認が機能する", async () => {
    const user = userEvent.setup();
    const { draftCalls } = setupShellFetch();
    currentPathname = "/tenant";
    currentSearch = "";
    window.history.replaceState(null, "", "/tenant");
    const view = render(<Harness view="stores" />);
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );

    // 患者1の問診・薬歴入力へ切替て未保存下書きを入力。
    const footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    const textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "未保存の下書き1");

    // beforeunload が有効になる。
    const unloadEvent = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unloadEvent);
    expect(unloadEvent.defaultPrevented).toBe(true);

    // 患者2を開いて戻り、下書きが維持されていることを確認する。
    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(1).ref}`,
      "storeId=store-a",
      patientAt(1).ref,
    );
    expect(await screen.findByRole("heading", { level: 1, name: "患者 2" })).toBeVisible();

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );
    expect(await screen.findByRole("textbox", { name: "記載内容" })).toHaveValue("未保存の下書き1");

    // 未保存なしの患者2は即座に閉じる。
    const tabNav = screen.getByRole("navigation", { name: "患者詳細タブ" });
    await user.click(within(tabNav).getByRole("button", { name: "患者 2のタブを閉じる" }));
    expect(within(tabNav).queryByText("患者 2")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();

    // 未保存ありの患者1は確認ダイアログを出す。キャンセル→維持、保存して閉じる→保存API呼出後クローズ。
    await user.click(within(tabNav).getByRole("button", { name: "患者 1のタブを閉じる" }));
    const dialog = await screen.findByRole("dialog", { name: "未保存の薬歴があります" });
    await user.click(within(dialog).getByRole("button", { name: "キャンセル" }));
    expect(within(tabNav).getByText("患者 1")).toBeVisible();

    await user.click(within(tabNav).getByRole("button", { name: "患者 1のタブを閉じる" }));
    const saveDialog = await screen.findByRole("dialog", { name: "未保存の薬歴があります" });
    await user.click(within(saveDialog).getByRole("button", { name: "保存して閉じる" }));
    await waitFor(() => {
      expect(screen.queryByRole("navigation", { name: "患者詳細タブ" })).toBeNull();
    });
    expect(draftCalls).toHaveLength(1);
    expect(draftCalls[0]?.url).toContain("/events/event-1/draft");

    // 全タブ閉じた後は beforeunload が無効になる。
    const cleanUnloadEvent = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(cleanUnloadEvent);
    expect(cleanUnloadEvent.defaultPrevented).toBe(false);
  });

  it("AC-03: 店舗切替でキャンセルは維持し、部分失敗（409競合）時は成功・未変更タブを閉じて失敗タブだけ残して中止する", async () => {
    const user = userEvent.setup();
    let event2Mode: "fail" | "ok" = "fail";
    const { draftCalls } = setupShellFetch({
      draftHandler: (url) => {
        if (event2Mode === "fail" && url.includes("/events/event-2/draft")) {
          return new Response(JSON.stringify({ detail: "競合しました" }), { status: 409 });
        }
        const id = url.match(/\/events\/([^/]+)\/draft/)?.[1] ?? "event-1";
        return Response.json({ id, version: 2 });
      },
    });
    currentPathname = "/tenant";
    currentSearch = "";
    window.history.replaceState(null, "", "/tenant");
    const view = render(<Harness view="stores" />);
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );

    // 患者1（未保存）
    let footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    let textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "保存成功する下書き");

    // 患者2（未保存・保存失敗する）
    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(1).ref}`,
      "storeId=store-a",
      patientAt(1).ref,
    );
    footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "保存失敗する下書き");

    // 患者3（未変更）
    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(2).ref}`,
      "storeId=store-a",
      patientAt(2).ref,
    );
    expect(await screen.findByRole("heading", { level: 1, name: "患者 3" })).toBeVisible();

    // 店舗一覧へ移動して店舗Bへ切替 → 確認ポップアップ → キャンセル維持。
    navigateTo(view.rerender, "stores", "/tenant", "");
    const storeBCard = screen.getByText("さくら支店").closest("li") as HTMLElement;
    await user.click(within(storeBCard).getByRole("link", { name: "店舗画面を開く" }));
    const confirmCancel = await screen.findByRole("dialog", { name: "店舗を切り替えますか？" });
    await user.click(within(confirmCancel).getByRole("button", { name: "キャンセル" }));
    expect(within(screen.getByRole("banner")).getByText("ログイン店舗: さくら本店")).toBeVisible();
    expect(draftCalls).toHaveLength(0);

    // 再度切替 → 続行 → 患者1と患者3は閉じ、失敗した患者2だけ残して切替中止。
    await user.click(within(storeBCard).getByRole("link", { name: "店舗画面を開く" }));
    const confirmProceed = await screen.findByRole("dialog", { name: "店舗を切り替えますか？" });
    await user.click(within(confirmProceed).getByRole("button", { name: "続行して切り替える" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/保存/);
    });
    const tabNav = screen.getByRole("navigation", { name: "患者詳細タブ" });
    expect(within(tabNav).queryByText("患者 1")).toBeNull();
    expect(within(tabNav).queryByText("患者 3")).toBeNull();
    expect(within(tabNav).getByText("患者 2")).toBeVisible();
    expect(within(screen.getByRole("banner")).getByText("ログイン店舗: さくら本店")).toBeVisible();
    // 未変更の患者3には保存APIを呼ばない。
    expect(draftCalls.map((c) => c.url)).toEqual([
      expect.stringContaining("/events/event-1/draft"),
      expect.stringContaining("/events/event-2/draft"),
    ]);

    // 失敗を解消して再実行すると全タブを閉じて店舗Bへ切り替える。
    event2Mode = "ok";
    await user.click(within(storeBCard).getByRole("link", { name: "店舗画面を開く" }));
    const retryDialog = await screen.findByRole("dialog", { name: "店舗を切り替えますか？" });
    await user.click(within(retryDialog).getByRole("button", { name: "続行して切り替える" }));
    await waitFor(() => {
      expect(screen.queryByRole("navigation", { name: "患者詳細タブ" })).toBeNull();
      expect(pushMock).toHaveBeenCalledWith("/tenant/stores/store-b");
    });
  });

  it("AC-04: ログアウト時に未保存タブだけ保存し、失敗時は失敗タブのみ残してログアウトを中止する（401はセッション失効へ委ねる）", async () => {
    const user = userEvent.setup();
    let mode: "fail500" | "fail401" | "ok" = "fail500";
    const { draftCalls, getLogoutCalls } = setupShellFetch({
      draftHandler: (url) => {
        if (url.includes("/events/event-2/draft")) {
          if (mode === "fail500") {
            return new Response(JSON.stringify({ detail: "サーバーエラー" }), { status: 500 });
          }
          if (mode === "fail401") {
            return new Response(JSON.stringify({ detail: "unauthorized" }), { status: 401 });
          }
        }
        const id = url.match(/\/events\/([^/]+)\/draft/)?.[1] ?? "event-1";
        return Response.json({ id, version: 2 });
      },
    });
    currentPathname = "/tenant";
    currentSearch = "";
    window.history.replaceState(null, "", "/tenant");
    const view = render(<Harness view="stores" />);
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );

    // 患者1（未保存）と患者2（未保存・失敗）
    let footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    let textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "ログアウト保存1");

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(1).ref}`,
      "storeId=store-a",
      patientAt(1).ref,
    );
    footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "ログアウト保存2");

    // 失敗時は患者1だけ閉じ患者2を残して logout API を呼ばない。
    await user.click(
      within(screen.getByRole("banner")).getByRole("button", { name: "担当 薬剤師" }),
    );
    await user.click(
      within(screen.getByRole("banner")).getByRole("button", { name: "ログアウト" }),
    );
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/保存/);
    });
    expect(getLogoutCalls()).toBe(0);
    const tabNav = screen.getByRole("navigation", { name: "患者詳細タブ" });
    expect(within(tabNav).queryByText("患者 1")).toBeNull();
    expect(within(tabNav).getByText("患者 2")).toBeVisible();
    expect(draftCalls).toHaveLength(2);

    // 成功時は保存して全タブ閉じ後にログアウトを実行する。
    mode = "ok";
    await user.click(
      within(screen.getByRole("banner")).getByRole("button", { name: "ログアウト" }),
    );
    await waitFor(() => {
      expect(getLogoutCalls()).toBe(1);
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
  });

  it("AC-03: 保存中の 401 は既存セッション失効処理（/login?next=...）へ委ねる", async () => {
    const user = userEvent.setup();
    setupShellFetch({
      draftHandler: () => new Response(JSON.stringify({ detail: "unauthorized" }), { status: 401 }),
    });
    currentPathname = "/tenant/patients/pat_000000000001";
    currentSearch = "storeId=store-a";
    window.history.replaceState(null, "", `${currentPathname}?${currentSearch}`);
    render(<Harness view="detail" patientRef={patientAt(0).ref} />);

    const footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    const textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "失効テスト下書き");

    await user.click(
      within(screen.getByRole("banner")).getByRole("button", { name: "担当 薬剤師" }),
    );
    await user.click(
      within(screen.getByRole("banner")).getByRole("button", { name: "ログアウト" }),
    );
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith(expect.stringMatching(/^\/login\?next=/));
    });
  });

  it("AC-04: 表示中タブが成功して閉じ、別タブが失敗して残った際に閉じたタブが復活せず失敗タブへ誘導される", async () => {
    const user = userEvent.setup();
    setupShellFetch({
      draftHandler: (url) => {
        if (url.includes("/events/event-2/draft")) {
          return new Response(JSON.stringify({ detail: "競合エラー" }), { status: 409 });
        }
        const id = url.match(/\/events\/([^/]+)\/draft/)?.[1] ?? "event-1";
        return Response.json({ id, version: 2 });
      },
    });
    currentPathname = "/tenant";
    currentSearch = "";
    window.history.replaceState(null, "", "/tenant");
    const view = render(<Harness view="stores" />);
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );

    // 患者1（成功）と患者2（失敗）に未保存下書きを入力したあと、患者1を表示した状態でログアウトする。
    let footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    let textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "表示中成功下書き");

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(1).ref}`,
      "storeId=store-a",
      patientAt(1).ref,
    );
    footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "裏側失敗下書き");

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );
    expect(await screen.findByRole("textbox", { name: "記載内容" })).toHaveValue(
      "表示中成功下書き",
    );

    await user.click(
      within(screen.getByRole("banner")).getByRole("button", { name: "担当 薬剤師" }),
    );
    await user.click(
      within(screen.getByRole("banner")).getByRole("button", { name: "ログアウト" }),
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/ログアウトを中止しました/);
    });
    const tabNav = screen.getByRole("navigation", { name: "患者詳細タブ" });
    expect(within(tabNav).queryByText("患者 1")).toBeNull();
    expect(within(tabNav).getByText("患者 2")).toBeVisible();
    expect(pushMock).toHaveBeenCalledWith(
      expect.stringContaining(`/tenant/patients/${patientAt(1).ref}?storeId=store-a`),
    );
  });

  it("詳細取得完了前に別画面リンク（患者一覧）をクリックした場合、遅延応答の replaceState で遷移先を上書きしない", async () => {
    const user = userEvent.setup();
    let releaseDetail: () => void = () => {};
    const detailGate = new Promise<void>((resolve) => {
      releaseDetail = resolve;
    });

    setupShellFetch();
    const origImpl = vi.mocked(globalThis.fetch).getMockImplementation();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.includes(`/patients/${patientAt(0).ref}`)) {
        await detailGate;
        return Response.json(makeDetail(patientAt(0), "store-a"));
      }
      if (origImpl) return origImpl(input, init);
      return Response.json({});
    });

    currentPathname = "/tenant";
    currentSearch = "";
    window.history.replaceState(null, "", "/tenant");
    const view = render(<Harness view="stores" />);
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    navigateTo(view.rerender, "list", "/tenant/patients", "storeId=store-a");
    const row1 = await screen.findByRole("row", { name: /患者 1/ });
    await user.click(within(row1).getByRole("button", { name: "患者 1" }));
    expect(await screen.findByRole("navigation", { name: "患者詳細タブ" })).toBeVisible();

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );

    const replaceStateSpy = vi.spyOn(window.history, "replaceState");
    const header = screen.getByRole("banner");
    await user.click(within(header).getByRole("link", { name: "患者一覧" }));

    releaseDetail();
    expect(await screen.findByRole("region", { name: "患者プロフィール" })).toBeVisible();
    await waitFor(() => {
      expect(replaceStateSpy).not.toHaveBeenCalled();
    });
  });

  it("AC-03 / Blocking#1: 409競合と再取得でサーバー版が進んでも失敗タブの未保存下書きは消えず競合案内を表示する", async () => {
    const user = userEvent.setup();
    let event2Refetched = false;
    setupShellFetch({
      draftHandler: (url) => {
        if (url.includes("/events/event-2/draft")) {
          event2Refetched = true;
          return new Response(JSON.stringify({ detail: "版競合エラー" }), { status: 409 });
        }
        const id = url.match(/\/events\/([^/]+)\/draft/)?.[1] ?? "event-1";
        return Response.json({ id, version: 2 });
      },
    });
    const origImpl = vi.mocked(globalThis.fetch).getMockImplementation();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (event2Refetched && url.includes(`/patients/${patientAt(1).ref}`)) {
        const updated = makeDetail(patientAt(1), "store-a");
        updated.selected_event.version = 2;
        updated.selected_event.draft = { SOAP: "他者更新済み本文" };
        updated.selected_event.effective_entries = { SOAP: "他者更新済み本文" };
        if (updated.events[0]) {
          updated.events[0].version = 2;
          updated.events[0].draft = { SOAP: "他者更新済み本文" };
          updated.events[0].effective_entries = { SOAP: "他者更新済み本文" };
        }
        return Response.json(updated);
      }
      if (origImpl) return origImpl(input, init);
      return Response.json({});
    });

    currentPathname = "/tenant";
    currentSearch = "";
    window.history.replaceState(null, "", "/tenant");
    const view = render(<Harness view="stores" />);
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );
    let footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    let textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "保存成功する下書き");

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(1).ref}`,
      "storeId=store-a",
      patientAt(1).ref,
    );
    footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "保存失敗する下書き");

    navigateTo(view.rerender, "stores", "/tenant", "");
    const storeBCard = screen.getByText("さくら支店").closest("li") as HTMLElement;
    await user.click(within(storeBCard).getByRole("link", { name: "店舗画面を開く" }));
    await user.click(
      within(await screen.findByRole("dialog", { name: "店舗を切り替えますか？" })).getByRole(
        "button",
        { name: "続行して切り替える" },
      ),
    );
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/店舗切替を中止しました/);
    });

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(1).ref}`,
      "storeId=store-a",
      patientAt(1).ref,
    );
    expect(
      await screen.findByText(/他の画面または担当者によりサーバー側の薬歴が更新されています/),
    ).toBeVisible();
    expect(screen.getByRole("textbox", { name: "記載内容" })).toHaveValue("保存失敗する下書き");
  });

  it("AC-02 / Blocking#2: 一括保存中は入力欄と下書き保存ボタンを無効化する", async () => {
    const user = userEvent.setup();
    let releaseSave: () => void = () => {};
    const saveGate = new Promise<void>((resolve) => {
      releaseSave = resolve;
    });
    setupShellFetch({
      draftHandler: async () => {
        await saveGate;
        return Response.json({ id: "event-1", version: 2 });
      },
    });

    currentPathname = "/tenant";
    currentSearch = "";
    window.history.replaceState(null, "", "/tenant");
    const view = render(<Harness view="stores" />);
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );
    const footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    const textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "一括保存中テスト");

    await user.click(
      within(screen.getByRole("banner")).getByRole("button", { name: "担当 薬剤師" }),
    );
    await user.click(
      within(screen.getByRole("banner")).getByRole("button", { name: "ログアウト" }),
    );

    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "記載内容" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "下書きを保存" })).toBeDisabled();
    });

    releaseSave();
    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
  });

  it("AC-02 / Blocking#5: 個別タブ閉じの破棄確認と保存失敗（403）時のダイアログ維持・回復を確認する", async () => {
    const user = userEvent.setup();
    let failMode: "forbidden" | "ok" = "forbidden";
    const { draftCalls } = setupShellFetch({
      draftHandler: () => {
        if (failMode === "forbidden") {
          return new Response(JSON.stringify({ detail: "権限がありません" }), { status: 403 });
        }
        return Response.json({ id: "event-1", version: 2 });
      },
    });

    currentPathname = "/tenant";
    currentSearch = "";
    window.history.replaceState(null, "", "/tenant");
    const view = render(<Harness view="stores" />);
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );
    const footer = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer).getByRole("tab", { name: "問診・薬歴入力" }));
    const textarea = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea);
    await user.type(textarea, "個別閉じテスト下書き");

    const tabNav = screen.getByRole("navigation", { name: "患者詳細タブ" });
    // 保存して閉じるが 403 失敗したときはダイアログ・タブ・下書きを維持しエラー表示する。
    await user.click(within(tabNav).getByRole("button", { name: "患者 1のタブを閉じる" }));
    const failDialog = await screen.findByRole("dialog", { name: "未保存の薬歴があります" });
    await user.click(within(failDialog).getByRole("button", { name: "保存して閉じる" }));
    await waitFor(() => {
      expect(within(failDialog).getByRole("alert")).toHaveTextContent("権限がありません");
    });
    expect(within(tabNav).getByText("患者 1")).toBeVisible();
    expect(within(tabNav).getByText("保存失敗")).toBeVisible();

    // 権限回復後に再試行すると保存して閉じる。
    failMode = "ok";
    await user.click(within(failDialog).getByRole("button", { name: "保存して閉じる" }));
    await waitFor(() => {
      expect(screen.queryByRole("navigation", { name: "患者詳細タブ" })).toBeNull();
    });
    expect(draftCalls).toHaveLength(2);

    // 改めて一覧経由で患者1を開き未保存下書きを入力し、「破棄して閉じる」を選ぶと保存 API を呼ばずに閉じ beforeunload も無効になる。
    navigateTo(view.rerender, "list", "/tenant/patients", "storeId=store-a");
    await screen.findByRole("row", { name: /患者 1/ });
    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );
    const footer2 = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footer2).getByRole("tab", { name: "問診・薬歴入力" }));
    const textarea2 = await screen.findByRole("textbox", { name: "記載内容" });
    await user.clear(textarea2);
    await user.type(textarea2, "破棄する下書き");

    const tabNav2 = screen.getByRole("navigation", { name: "患者詳細タブ" });
    await user.click(within(tabNav2).getByRole("button", { name: "患者 1のタブを閉じる" }));
    const discardDialog = await screen.findByRole("dialog", { name: "未保存の薬歴があります" });
    await user.click(within(discardDialog).getByRole("button", { name: "破棄して閉じる" }));
    await waitFor(() => {
      expect(screen.queryByRole("navigation", { name: "患者詳細タブ" })).toBeNull();
    });
    expect(draftCalls).toHaveLength(2);
    const unloadEvent = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unloadEvent);
    expect(unloadEvent.defaultPrevented).toBe(false);
  });

  it("INV-C1 / Blocking#5: 管理系店舗切替2導線でもタブが開いていれば確認ダイアログが表示される", async () => {
    const user = userEvent.setup();
    setupShellFetch();
    const origImpl = vi.mocked(globalThis.fetch).getMockImplementation();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/tenant/stores")) {
        return Response.json({
          admin_tier: "store_admin",
          is_corporation_admin: false,
          is_corporation_viewer: false,
          recommended_route: "/tenant",
          empty_state_kind: "none",
          stores: [
            { ...storeA, is_store_admin: true },
            { ...storeB, is_store_admin: false },
          ],
        });
      }
      if (url.endsWith("/api/tenant/stores/store-b")) {
        return Response.json({
          ...storeB,
          can_edit: false,
          is_corporation_admin: false,
          is_corporation_viewer: false,
          is_store_admin: false,
        });
      }
      if (origImpl) return origImpl(input, init);
      return Response.json({});
    });

    currentPathname = "/tenant";
    currentSearch = "";
    window.history.replaceState(null, "", "/tenant");
    const view = render(<Harness view="stores" />);
    const storeACard = (await screen.findByText("さくら本店")).closest("li") as HTMLElement;
    await user.click(within(storeACard).getByRole("link", { name: "店舗画面を開く" }));

    navigateTo(
      view.rerender,
      "detail",
      `/tenant/patients/${patientAt(0).ref}`,
      "storeId=store-a",
      patientAt(0).ref,
    );
    const tabNavAfterDetail = await screen.findByRole("navigation", { name: "患者詳細タブ" });
    expect(within(tabNavAfterDetail).getAllByRole("listitem")).toHaveLength(1);
    expect(within(tabNavAfterDetail).queryByText(/開いている患者:/)).toBeNull();

    // 1. TenantManageStoresContainer（「業務画面を開く」）
    navigateTo(view.rerender, "manageStores", "/tenant/manage/stores", "");
    const storeBLink = await screen.findByRole("link", { name: "業務画面を開く" });
    await user.click(storeBLink);
    const dialog1 = await screen.findByRole("dialog", { name: "店舗を切り替えますか？" });
    await user.click(within(dialog1).getByRole("button", { name: "キャンセル" }));

    // 2. TenantManageStoreDetailContainer（「店舗業務画面へ戻る」）
    navigateTo(
      view.rerender,
      "manageStoreDetail",
      "/tenant/manage/stores/store-b",
      "",
      undefined,
      "store-b",
    );
    const backLink = await screen.findByRole("link", { name: "店舗業務画面へ戻る" });
    await user.click(backLink);
    const dialog2 = await screen.findByRole("dialog", { name: "店舗を切り替えますか？" });
    await user.click(within(dialog2).getByRole("button", { name: "キャンセル" }));
    expect(
      within(screen.getByRole("navigation", { name: "患者詳細タブ" })).getAllByRole("listitem"),
    ).toHaveLength(1);
  });
});
