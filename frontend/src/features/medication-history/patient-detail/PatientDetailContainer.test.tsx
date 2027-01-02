import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { PatientDetailContainer } from "./PatientDetailContainer";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/patients/pat_0123456789ab",
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const PATIENT_REF = "pat_0123456789ab";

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

function storeLandingResponse({
  accessMode = "full",
  permissions = [
    "medication_history_read",
    "medication_history_write",
    "medication_history_confirm",
  ],
  extraStores = [],
}: {
  accessMode?: "full" | "read_only";
  permissions?: string[];
  extraStores?: Array<Record<string, unknown>>;
} = {}) {
  return Response.json({
    admin_tier: "store_user",
    is_corporation_admin: false,
    recommended_route: "/tenant/stores/store-a",
    empty_state_kind: "none",
    stores: [
      {
        id: "store-a",
        name: "さくら本店",
        access_mode: accessMode,
        permissions,
        business_status: accessMode === "full" ? "open" : "suspended",
        closed_store_view_enabled: accessMode === "read_only",
        is_store_admin: false,
      },
      ...extraStores,
    ],
  });
}

function makeEvent({
  id,
  publicRef,
  occurredAt,
  draftText,
  confirmedAt = null,
  version = 2,
  checklist = ["SOAP"],
  storeId = "store-a",
  draftEntries,
}: {
  id: string;
  publicRef: string;
  occurredAt: string;
  draftText: string | null;
  confirmedAt?: string | null;
  version?: number;
  checklist?: string[];
  storeId?: string;
  draftEntries?: Record<string, string>;
}) {
  const entries = draftEntries ?? (draftText === null ? null : { SOAP: draftText });
  return {
    id,
    public_ref: publicRef,
    store_id: storeId,
    store_name: "さくら本店",
    event_type_id: "prescription",
    event_type_name: "処方箋受付",
    occurred_at: occurredAt,
    version,
    settings: {
      corporation_version: null,
      store_version: null,
      checklist,
      nsips_change_policy: "reopen",
    },
    draft: entries,
    author_id: entries === null ? null : "user-pharmacist-1",
    confirmed_by: confirmedAt ? "user-pharmacist-1" : null,
    confirmed_at: confirmedAt,
    draft_on_behalf_of_user_id: null,
    nsips_receipt_version: null,
    reopen_pending: false,
    nsips_change_visible: false,
    scheduled_at: null,
    progress_status: confirmedAt ? "confirmed" : entries ? "draft" : "unstarted",
    is_future_scheduled: false,
    dispensed_medications: [
      {
        brand_name: "テスト処方薬A",
        generic_name: "一般名A",
        ingredient_name: "成分A",
      },
    ],
    clinical_profile_snapshot: null,
    effective_entries: entries,
    has_confirmed_revisions: false,
  };
}

const LATEST_EVENT = makeEvent({
  id: "event-latest",
  publicRef: "cev_000000000002",
  occurredAt: "2027-01-15T11:00:00+09:00",
  draftText: "最新の服薬指導メモ",
  confirmedAt: null,
  version: 2,
});

const PAST_EVENT = makeEvent({
  id: "event-past",
  publicRef: "cev_000000000001",
  occurredAt: "2027-01-10T10:00:00+09:00",
  draftText: "過去の確定済み服薬指導メモ",
  confirmedAt: "2027-01-10T11:00:00+09:00",
  version: 3,
});

function patientDetailResponse({
  selectedEvent = LATEST_EVENT,
  latestEventRef = LATEST_EVENT.public_ref,
  events = [LATEST_EVENT, PAST_EVENT],
  includeForbiddenExtraFields = false,
  profilePublicRef = PATIENT_REF,
  fullName = "山田 太郎",
  fullNameKana = "ヤマダ タロウ",
  hasNext = false,
}: {
  selectedEvent?: ReturnType<typeof makeEvent> | null;
  latestEventRef?: string | null;
  events?: Array<ReturnType<typeof makeEvent>>;
  includeForbiddenExtraFields?: boolean;
  profilePublicRef?: string;
  fullName?: string;
  fullNameKana?: string;
  hasNext?: boolean;
} = {}) {
  const isViewingPast =
    selectedEvent !== null &&
    latestEventRef !== null &&
    selectedEvent.public_ref !== latestEventRef;
  return Response.json({
    profile: {
      public_ref: profilePublicRef,
      full_name: fullName,
      full_name_kana: fullNameKana,
      birth_date: "1990-01-15",
      age: 37,
      sex: "male",
      last_visit_date: "2027-01-15",
      height_cm: "170.5",
      weight_kg: "65.2",
      address: "東京都千代田区1-1-1",
      phone: "03-1111-2222",
      allergies: ["ペニシリン"],
      adverse_reactions: ["発疹"],
      concomitant_medications: [
        { brand_name: "併用市販薬B", generic_name: "", ingredient_name: "" },
      ],
      has_ongoing_precaution: true,
      version: 1,
      ...(includeForbiddenExtraFields
        ? {
            patient_id: "patient-secret-01",
            clinical_profile_number: "profile-secret-01",
            insurance_number: "insurance-secret-01",
            external_patient_number: "external-secret-01",
          }
        : {}),
    },
    latest_event_ref: latestEventRef,
    selected_event: selectedEvent,
    is_viewing_past_reception: isViewingPast,
    events,
    total_count: events.length,
    page: 1,
    page_size: 50,
    has_next: hasNext,
    history_order: "newest_first",
  });
}

/** 共通の詳細取得モック。個別ハンドラが未定義なら空配列を返す。 */
function setupDetailFetch({
  permissions,
  extraStores = [],
  detailHandler,
}: {
  permissions?: string[];
  extraStores?: Array<Record<string, unknown>>;
  detailHandler: (url: string, init?: RequestInit) => Response | Promise<Response> | undefined;
}) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
    if (url.endsWith("/api/tenant/stores"))
      return storeLandingResponse({ permissions, extraStores });
    if (url.includes("/event-types")) return eventTypesResponse();
    const handled = detailHandler(url, init);
    if (handled) return handled;
    return Response.json([]);
  });
}

function eventTypesResponse() {
  return Response.json([
    { id: "prescription", name: "処方箋受付", custom: false, active: true },
    { id: "in_person", name: "来局相談", custom: false, active: true },
  ]);
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/tenant/patients/pat_0123456789ab");
});

describe("患者詳細（PatientDetailContainer）", () => {
  it("AC-01 / AC-02 / AC-06: 3カラムとフッター5機能（既存4機能＋使用薬剤履歴）を表示し、8項目表示と禁止識別子非露出および中央切替を検証する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}`)) {
        return patientDetailResponse({ includeForbiddenExtraFields: true });
      }
      return Response.json([]);
    });

    const { container } = render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    // 3カラム（左プロフィール・中央履歴表示・右今回確認）と下部フッターが表示される。
    const profileRegion = await screen.findByRole("region", { name: "患者プロフィール" });
    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    const rightRegion = screen.getByRole("region", { name: "今回処方・薬歴確認" });
    const footerBar = screen.getByRole("tablist", { name: "患者詳細機能バー" });

    // AC-02: 上部見出しに基本情報、左列サマリーに臨床・連絡先情報が表示される。
    expect(screen.getByRole("heading", { level: 1, name: "山田 太郎" })).toBeVisible();
    expect(screen.getByText("ヤマダ タロウ")).toBeVisible();
    expect(screen.getByText(/1990-01-15/)).toBeVisible();
    expect(screen.getByText(/37歳/)).toBeVisible();
    expect(screen.getByText("男性")).toBeVisible();
    expect(screen.getByText(/170\.5cm/)).toBeVisible();
    expect(screen.getByText(/65\.2kg/)).toBeVisible();
    expect(within(profileRegion).getByRole("heading", { name: "サマリー" })).toBeVisible();
    expect(within(profileRegion).getByText("東京都千代田区1-1-1")).toBeVisible();
    expect(within(profileRegion).getByText("03-1111-2222")).toBeVisible();
    expect(within(profileRegion).getByText("2027-01-15")).toBeVisible();
    expect(within(profileRegion).getByText("ペニシリン")).toBeVisible();
    expect(within(profileRegion).getByText("併用市販薬B")).toBeVisible();

    // AC-02: 禁止識別子（頭書き番号・保険記号番号・内部患者ID・レセコン患者番号）を画面に表示しない。
    expect(container.innerHTML).not.toMatch(/(?:patient|profile|insurance|external)-secret-/);
    for (const forbiddenLabel of ["頭書き番号", "保険記号番号", "内部患者ID", "レセコン患者番号"]) {
      expect(screen.queryByText(forbiddenLabel)).toBeNull();
    }

    // AC-06: フッターには残薬確認を除く7機能を表示する。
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
    expect(within(footerBar).queryByRole("tab", { name: "残薬確認" })).toBeNull();

    // AC-01: フッター選択で中央カラムが切り替わる。
    expect(within(centerRegion).getByRole("heading", { name: "タイムライン" })).toBeVisible();
    expect(within(rightRegion).getByText("最新の服薬指導メモ")).toBeVisible();

    await user.click(within(footerBar).getByRole("tab", { name: "サマリー" }));
    expect(within(centerRegion).getByText(/ペニシリン/)).toBeVisible();
    expect(within(centerRegion).getByText(/併用市販薬B/)).toBeVisible();

    await user.click(within(footerBar).getByRole("tab", { name: "問診・薬歴入力" }));
    expect(within(centerRegion).getByRole("textbox", { name: "記載内容" })).toBeVisible();
    expect(within(centerRegion).getByRole("button", { name: "下書きを保存" })).toBeVisible();

    // フッター tablist は tabpanel を参照し、左右矢印キーでフォーカスと選択が移動する。
    const timelineTab = within(footerBar).getByRole("tab", { name: "タイムライン" });
    expect(timelineTab).toHaveAttribute("aria-controls", "patient-detail-center-panel");
    const tabpanel = within(centerRegion).getByRole("tabpanel");
    expect(tabpanel).toHaveAttribute("aria-labelledby", "patient-detail-tab-inquiry");
    timelineTab.focus();
    await user.keyboard("{ArrowRight}");
    const summaryTab = within(footerBar).getByRole("tab", { name: "サマリー" });
    expect(summaryTab).toHaveAttribute("aria-selected", "true");
    expect(document.activeElement).toBe(summaryTab);
    expect(within(centerRegion).getByText(/ペニシリン/)).toBeVisible();
    await user.keyboard("{ArrowLeft}");
    expect(timelineTab).toHaveAttribute("aria-selected", "true");
    expect(document.activeElement).toBe(timelineTab);
  });

  it("AC-03: receptionId未指定時の最新受付URL同期、過去受付警告バナー、最新へ戻る、popstate連動を検証する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}`)) {
        const parsed = new URL(url, "http://localhost");
        const receptionRef = parsed.searchParams.get("reception_ref");
        if (receptionRef === PAST_EVENT.public_ref) {
          return patientDetailResponse({ selectedEvent: PAST_EVENT });
        }
        return patientDetailResponse({ selectedEvent: LATEST_EVENT });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    let rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });

    // receptionId 未指定時は最新受付へ URL 同期され、過去警告バナーは出ない。
    await waitFor(() => {
      const params = new URLSearchParams(window.location.search);
      expect(params.get("storeId")).toBe("store-a");
      expect(params.get("receptionId")).toBe(LATEST_EVENT.public_ref);
    });
    expect(within(rightRegion).queryByText(/過去の受付を閲覧しています/)).toBeNull();
    expect(within(rightRegion).queryByRole("button", { name: "最新の受付に戻る" })).toBeNull();

    // タイムラインから過去受付を選択すると画面全体と URL が連動し、警告バナーと戻るボタンが出る。
    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    await user.click(within(centerRegion).getByRole("button", { name: /処方箋受付.*確定/ }));

    // 受付切替中は前データを表示しないため、切替後の領域を取り直してから検証する。
    rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });
    expect(await within(rightRegion).findByText(/過去の受付を閲覧しています/)).toBeVisible();
    expect(within(rightRegion).getByText("過去の確定済み服薬指導メモ")).toBeVisible();
    await waitFor(() => {
      expect(new URLSearchParams(window.location.search).get("receptionId")).toBe(
        PAST_EVENT.public_ref,
      );
    });

    // 「最新の受付に戻る」を押すと最新受付へ戻り、警告バナーが消える。
    await user.click(within(rightRegion).getByRole("button", { name: "最新の受付に戻る" }));
    await waitFor(() => {
      expect(screen.queryByText(/過去の受付を閲覧しています/)).toBeNull();
      expect(new URLSearchParams(window.location.search).get("receptionId")).toBe(
        LATEST_EVENT.public_ref,
      );
    });

    // ブラウザー履歴移動（popstate）でも対象受付が切り替わる。
    act(() => {
      window.history.replaceState(
        null,
        "",
        `/tenant/patients/${PATIENT_REF}?storeId=store-a&receptionId=${PAST_EVENT.public_ref}`,
      );
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });
    expect(await within(rightRegion).findByText(/過去の受付を閲覧しています/)).toBeVisible();
  });

  it("AC-03: 実績イベントが0件の患者ではURLにreceptionIdを付与しない", async () => {
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}`)) {
        return patientDetailResponse({
          selectedEvent: null,
          latestEventRef: null,
          events: [],
        });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    await screen.findByRole("region", { name: "患者プロフィール" });
    expect(new URLSearchParams(window.location.search).get("receptionId")).toBeNull();
  });

  it("AC-04: 新規受付を記録でき、今回記載をプレビュー→確定の2段階フローで確定できる", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const createdRequests: Array<Record<string, unknown>> = [];
    let confirmedCalled = false;
    let currentEvents = [LATEST_EVENT, PAST_EVENT];
    let selected = LATEST_EVENT;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return storeLandingResponse();
      if (url.includes("/event-types")) return eventTypesResponse();
      if (method === "POST" && url.endsWith(`/patients/${PATIENT_REF}/events`)) {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        createdRequests.push(body);
        const created = makeEvent({
          id: "event-new",
          publicRef: "cev_000000000003",
          occurredAt: "2027-01-15T11:45:00+09:00",
          draftText: null,
          version: 1,
        });
        currentEvents = [created, ...currentEvents];
        selected = created;
        return Response.json(created, { status: 201 });
      }
      if (method === "POST" && url.includes(`/events/${LATEST_EVENT.id}/confirm`)) {
        confirmedCalled = true;
        selected = {
          ...LATEST_EVENT,
          confirmed_at: "2027-01-15T11:55:00+09:00",
          confirmed_by: "user-pharmacist-1",
          progress_status: "confirmed",
          version: 3,
        };
        currentEvents = [selected, PAST_EVENT];
        return Response.json({ id: LATEST_EVENT.id, version: 3 });
      }
      if (url.includes(`/patients/${PATIENT_REF}`)) {
        return patientDetailResponse({
          selectedEvent: selected,
          latestEventRef: currentEvents[0]?.public_ref ?? null,
          events: currentEvents,
        });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });

    // 2段階フロー: 確定プレビュー → プレビューダイアログ確認 → 確定を実行。
    await user.click(within(rightRegion).getByRole("button", { name: "確定プレビュー" }));
    expect(confirmedCalled).toBe(false);
    const previewDialog = await screen.findByRole("dialog", { name: "薬歴確定プレビュー" });
    expect(within(previewDialog).getByText("最新の服薬指導メモ")).toBeVisible();
    await user.click(within(previewDialog).getByRole("button", { name: "確定を実行" }));
    await waitFor(() => {
      expect(confirmedCalled).toBe(true);
    });

    // 「＋新規受付を記録」から公開参照キー API で新規受付を作成できる。
    await user.click(within(rightRegion).getByRole("button", { name: "＋新規受付を記録" }));
    const createDialog = await screen.findByRole("dialog", { name: "新規受付を記録" });
    await user.click(within(createDialog).getByRole("button", { name: "受付を登録" }));
    await waitFor(() => {
      expect(createdRequests).toHaveLength(1);
    });
    expect(createdRequests[0]).not.toHaveProperty("patient_id");
    expect(createdRequests[0]).not.toHaveProperty("evidence");
  });

  it("AC-04: 閲覧専用店舗では新規受付・記載・確定・プロフィール編集を表示せず操作できない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    let writeCalls = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (init?.method ?? "GET").toUpperCase();
      if (method !== "GET") writeCalls += 1;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) {
        return storeLandingResponse({ accessMode: "read_only" });
      }
      if (url.includes("/event-types")) return eventTypesResponse();
      if (url.includes(`/patients/${PATIENT_REF}`)) {
        return patientDetailResponse({ selectedEvent: LATEST_EVENT });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    expect(screen.getByText(/閲覧専用/)).toBeVisible();

    await user.click(within(footerBar).getByRole("tab", { name: "問診・薬歴入力" }));
    for (const buttonName of [
      "＋新規受付を記録",
      "下書きを保存",
      "確定プレビュー",
      "確定を実行",
      "プロフィールを編集",
    ]) {
      expect(screen.queryByRole("button", { name: buttonName })).toBeNull();
    }
    expect(writeCalls).toBe(0);
  });

  it("AC-04 / INV-E4: 複数項目の未保存編集は保存済みプレビューでは確定できず、保存後の同一版で確定し本文が一致する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const multiEvent = makeEvent({
      id: "event-multi",
      publicRef: "cev_0000000000b1",
      occurredAt: "2027-01-15T11:00:00+09:00",
      draftText: null,
      draftEntries: { S: "主訴メモ", O: "所見メモ" },
      checklist: ["S", "O"],
      version: 2,
    });
    let current = multiEvent;
    const draftRequests: Array<{ url: string; body: Record<string, unknown> }> = [];
    const confirmRequests: Array<{ url: string; body: Record<string, unknown> }> = [];
    setupDetailFetch({
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (method === "PUT" && url.includes(`/events/${multiEvent.id}/draft`)) {
          const body = JSON.parse(String(init?.body ?? "{}")) as {
            entries: Record<string, string>;
          };
          draftRequests.push({ url, body: body as Record<string, unknown> });
          current = {
            ...current,
            version: 3,
            draft: body.entries,
            effective_entries: body.entries,
          };
          return Response.json({ id: multiEvent.id, version: 3 });
        }
        if (method === "POST" && url.includes(`/events/${multiEvent.id}/confirm`)) {
          confirmRequests.push({
            url,
            body: JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>,
          });
          current = {
            ...current,
            version: 4,
            confirmed_at: "2027-01-15T12:00:00+09:00",
            confirmed_by: "user-pharmacist-1",
            progress_status: "confirmed",
          };
          return Response.json({ id: multiEvent.id, version: 4 });
        }
        if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
          return patientDetailResponse({
            selectedEvent: current,
            latestEventRef: current.public_ref,
            events: [current],
          });
        }
        return undefined;
      },
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    const rightRegion = screen.getByRole("region", { name: "今回処方・薬歴確認" });
    const footerBar = screen.getByRole("tablist", { name: "患者詳細機能バー" });

    await user.click(within(footerBar).getByRole("tab", { name: "問診・薬歴入力" }));
    const oField = within(centerRegion).getByRole("textbox", { name: "記載内容（O）" });
    await user.clear(oField);
    await user.type(oField, "編集後の所見");

    // 未保存変更がある間は、プレビューは保存済み本文を示し確定できない。
    await user.click(within(rightRegion).getByRole("button", { name: "確定プレビュー" }));
    const previewDialog = await screen.findByRole("dialog", { name: "薬歴確定プレビュー" });
    expect(within(previewDialog).getByText(/主訴メモ/)).toBeVisible();
    expect(within(previewDialog).getByText(/所見メモ/)).toBeVisible();
    expect(within(previewDialog).queryByText(/編集後の所見/)).toBeNull();
    expect(within(previewDialog).getByRole("button", { name: "確定を実行" })).toBeDisabled();
    expect(confirmRequests).toHaveLength(0);
    await user.click(within(previewDialog).getByRole("button", { name: "ダイアログを閉じる" }));

    // 項目単位で保存され、既存の S 項目は失われない。
    await user.click(within(centerRegion).getByRole("button", { name: "下書きを保存" }));
    await waitFor(() => {
      expect(draftRequests).toHaveLength(1);
    });
    expect(draftRequests[0]?.url).toContain(`/stores/store-a/events/${multiEvent.id}/draft`);
    expect(draftRequests[0]?.body).toMatchObject({
      version: 2,
      entries: { S: "主訴メモ", O: "編集後の所見" },
    });
    await waitFor(() => {
      expect(within(centerRegion).getByRole("textbox", { name: "記載内容（O）" })).toHaveValue(
        "編集後の所見",
      );
    });

    // 保存済みの同じ版（version 3）でプレビューし、確定後の本文がプレビューと一致する。
    await user.click(within(rightRegion).getByRole("button", { name: "確定プレビュー" }));
    const savedPreview = await screen.findByRole("dialog", { name: "薬歴確定プレビュー" });
    expect(within(savedPreview).getByText(/主訴メモ/)).toBeVisible();
    expect(within(savedPreview).getByText(/編集後の所見/)).toBeVisible();
    await user.click(within(savedPreview).getByRole("button", { name: "確定を実行" }));
    await waitFor(() => {
      expect(confirmRequests).toHaveLength(1);
    });
    expect(confirmRequests[0]?.body).toMatchObject({ version: 3 });
    expect(current.effective_entries).toEqual({ S: "主訴メモ", O: "編集後の所見" });
  });

  for (const permissionCase of [
    {
      label: "記載のみ権限では確定プレビューを表示せず保存は表示する",
      permissions: ["medication_history_read", "medication_history_write"],
      expectPreview: false,
      expectSave: true,
      selectedEvent: undefined,
    },
    {
      label: "確定のみ権限では確定プレビューを表示し保存は表示しない",
      permissions: ["medication_history_read", "medication_history_confirm"],
      expectPreview: true,
      expectSave: false,
      selectedEvent: undefined,
    },
  ]) {
    it(`AC-04 / INV-A1: ${permissionCase.label}`, async () => {
      const user = userEvent.setup();
      window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
      const selectedEvent = permissionCase.selectedEvent ?? LATEST_EVENT;
      setupDetailFetch({
        permissions: permissionCase.permissions,
        detailHandler: (url, init) => {
          const method = (init?.method ?? "GET").toUpperCase();
          if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
            return patientDetailResponse({
              selectedEvent,
              latestEventRef: selectedEvent.public_ref,
              events: [selectedEvent],
            });
          }
          return undefined;
        },
      });

      render(
        <QueryProvider>
          <PatientDetailContainer patientRef={PATIENT_REF} />
        </QueryProvider>,
      );

      const rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });
      expect(within(rightRegion).queryByRole("button", { name: "確定プレビュー" }) !== null).toBe(
        permissionCase.expectPreview,
      );

      const footerBar = screen.getByRole("tablist", { name: "患者詳細機能バー" });
      await user.click(within(footerBar).getByRole("tab", { name: "問診・薬歴入力" }));
      const centerRegion = screen.getByRole("region", { name: "履歴表示" });
      expect(within(centerRegion).queryByRole("button", { name: "下書きを保存" }) !== null).toBe(
        permissionCase.expectSave,
      );
    });
  }

  it("AC-04 / INV-A1: 確定済み受付では確定プレビューを表示しない", async () => {
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    setupDetailFetch({
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
          return patientDetailResponse({
            selectedEvent: PAST_EVENT,
            latestEventRef: PAST_EVENT.public_ref,
            events: [PAST_EVENT],
          });
        }
        return undefined;
      },
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });
    expect(within(rightRegion).queryByRole("button", { name: "確定プレビュー" })).toBeNull();
  });

  it("AC-04 / INV-A1: 別店舗の受付は記録元店舗へ保存・確定し、記録元店舗に権限がなければ操作を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const crossEvent = makeEvent({
      id: "event-cross",
      publicRef: "cev_0000000000b2",
      occurredAt: "2027-01-15T11:00:00+09:00",
      draftText: "別店舗の服薬指導メモ",
      storeId: "store-b",
      version: 2,
    });
    let current = crossEvent;
    const writeUrls: string[] = [];
    const storeB = (permissions: string[]) => ({
      id: "store-b",
      name: "さくら支店",
      access_mode: "full",
      permissions,
      business_status: "open",
      closed_store_view_enabled: false,
      is_store_admin: false,
    });
    const currentPermissions = [
      "medication_history_read",
      "medication_history_write",
      "medication_history_confirm",
    ];
    setupDetailFetch({
      extraStores: [storeB(currentPermissions)],
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (method === "PUT" && url.includes(`/events/${crossEvent.id}/draft`)) {
          writeUrls.push(url);
          current = { ...current, version: 3 };
          return Response.json({ id: crossEvent.id, version: 3 });
        }
        if (method === "POST" && url.includes(`/events/${crossEvent.id}/confirm`)) {
          writeUrls.push(url);
          return Response.json({ id: crossEvent.id, version: 4 });
        }
        if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
          return patientDetailResponse({
            selectedEvent: current,
            latestEventRef: current.public_ref,
            events: [current],
          });
        }
        return undefined;
      },
    });

    const element = (
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>
    );
    render(element);
    const rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });
    expect(within(rightRegion).getByRole("button", { name: "確定プレビュー" })).toBeVisible();

    const footerBar = screen.getByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "問診・薬歴入力" }));
    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    await user.click(within(centerRegion).getByRole("button", { name: "下書きを保存" }));
    await waitFor(() => {
      expect(writeUrls).toHaveLength(1);
    });
    expect(writeUrls[0]).toContain(`/stores/store-b/events/${crossEvent.id}/draft`);

    await user.click(within(rightRegion).getByRole("button", { name: "確定プレビュー" }));
    const previewDialog = await screen.findByRole("dialog", { name: "薬歴確定プレビュー" });
    await user.click(within(previewDialog).getByRole("button", { name: "確定を実行" }));
    await waitFor(() => {
      expect(writeUrls).toHaveLength(2);
    });
    expect(writeUrls[1]).toContain(`/stores/store-b/events/${crossEvent.id}/confirm`);
  });

  it("AC-04 / INV-A1: 記録元店舗に記載・確定権限がない別店舗受付では操作を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const crossEvent = makeEvent({
      id: "event-cross-denied",
      publicRef: "cev_0000000000b3",
      occurredAt: "2027-01-15T11:00:00+09:00",
      draftText: "別店舗の服薬指導メモ",
      storeId: "store-b",
      version: 2,
    });
    setupDetailFetch({
      extraStores: [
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
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
          return patientDetailResponse({
            selectedEvent: crossEvent,
            latestEventRef: crossEvent.public_ref,
            events: [crossEvent],
          });
        }
        return undefined;
      },
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });
    expect(within(rightRegion).queryByRole("button", { name: "確定プレビュー" })).toBeNull();

    const footerBar = screen.getByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "問診・薬歴入力" }));
    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    expect(within(centerRegion).queryByRole("button", { name: "下書きを保存" })).toBeNull();
    expect(within(centerRegion).getByRole("textbox", { name: "記載内容" })).toBeDisabled();
  });

  it("AC-03 / AC-05: receptionId省略の同一ルート遷移で最新受付へ再同期し、患者切替時は前データを表示せずURLも書き換えない", async () => {
    const OTHER_PATIENT_REF = "pat_0000000000ff";
    const OTHER_EVENT = makeEvent({
      id: "event-other-latest",
      publicRef: "cev_0000000000f1",
      occurredAt: "2027-01-16T09:00:00+09:00",
      draftText: "別人の服薬指導メモ",
      version: 1,
    });
    window.history.replaceState(
      null,
      "",
      `/tenant/patients/${PATIENT_REF}?storeId=store-a&receptionId=${LATEST_EVENT.public_ref}`,
    );
    let releaseOtherPatient: (() => void) | null = null;
    setupDetailFetch({
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (url.includes(`/patients/${OTHER_PATIENT_REF}`)) {
          return new Promise<Response>((resolve) => {
            releaseOtherPatient = () =>
              resolve(
                patientDetailResponse({
                  profilePublicRef: OTHER_PATIENT_REF,
                  fullName: "別人 花子",
                  fullNameKana: "ベツジン ハナコ",
                  selectedEvent: OTHER_EVENT,
                  latestEventRef: OTHER_EVENT.public_ref,
                  events: [OTHER_EVENT],
                }),
              );
          });
        }
        if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
          return patientDetailResponse();
        }
        return undefined;
      },
    });

    const { rerender } = render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );
    const rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });
    expect(within(rightRegion).getByText("最新の服薬指導メモ")).toBeVisible();

    // 同一ルートへ receptionId なしで遷移しても最新受付へ URL が再同期される。
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    rerender(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );
    await waitFor(() => {
      expect(new URLSearchParams(window.location.search).get("receptionId")).toBe(
        LATEST_EVENT.public_ref,
      );
    });

    // 別患者へ receptionId なしで遷移中は、前データも表示せず前患者の受付キーも URL に書き込まない。
    window.history.replaceState(null, "", `/tenant/patients/${OTHER_PATIENT_REF}?storeId=store-a`);
    rerender(
      <QueryProvider>
        <PatientDetailContainer patientRef={OTHER_PATIENT_REF} />
      </QueryProvider>,
    );
    expect(screen.queryByText("山田 太郎")).toBeNull();
    expect(screen.queryByRole("region", { name: "患者プロフィール" })).toBeNull();
    expect(new URLSearchParams(window.location.search).get("receptionId")).toBeNull();
    await act(async () => {
      releaseOtherPatient?.();
    });
    expect(await screen.findByRole("heading", { level: 1, name: "別人 花子" })).toBeVisible();
    await waitFor(() => {
      expect(new URLSearchParams(window.location.search).get("receptionId")).toBe(
        OTHER_EVENT.public_ref,
      );
    });
  });

  it("AC-04 / INV-E4: 確定済み受付では記載権限があっても入力・下書き保存・確定プレビューを操作できない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const confirmedEvent = makeEvent({
      id: "event-confirmed",
      publicRef: "cev_0000000000d9",
      occurredAt: "2027-01-15T12:00:00+09:00",
      draftText: "確定済みの指導メモ",
      confirmedAt: "2027-01-15T12:30:00+09:00",
      version: 3,
    });
    setupDetailFetch({
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
          return patientDetailResponse({
            selectedEvent: confirmedEvent,
            latestEventRef: confirmedEvent.public_ref,
            events: [confirmedEvent],
          });
        }
        return undefined;
      },
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });
    expect(within(rightRegion).queryByRole("button", { name: "確定プレビュー" })).toBeNull();

    const footerBar = screen.getByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "問診・薬歴入力" }));
    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    expect(within(centerRegion).queryByRole("button", { name: "下書きを保存" })).toBeNull();
    expect(within(centerRegion).getByRole("textbox", { name: "記載内容" })).toBeDisabled();
  });

  it("INV-D1: 受付日時は JST 暦日で表示し、新規受付の発生日時は JST として送信する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const jstBoundaryEvent = makeEvent({
      id: "event-jst",
      publicRef: "cev_0000000000c1",
      occurredAt: "2026-12-28T15:05:00Z",
      draftText: "JST境界メモ",
      version: 2,
    });
    const createdRequests: Array<Record<string, unknown>> = [];
    setupDetailFetch({
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (method === "POST" && url.endsWith(`/patients/${PATIENT_REF}/events`)) {
          createdRequests.push(JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>);
          return Response.json(
            makeEvent({
              id: "event-jst-new",
              publicRef: "cev_0000000000c2",
              occurredAt: "2027-01-15T11:45:00+09:00",
              draftText: null,
              version: 1,
            }),
            { status: 201 },
          );
        }
        if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
          return patientDetailResponse({
            selectedEvent: jstBoundaryEvent,
            latestEventRef: jstBoundaryEvent.public_ref,
            events: [jstBoundaryEvent],
          });
        }
        return undefined;
      },
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const centerRegion = await screen.findByRole("region", { name: "履歴表示" });
    const rightRegion = screen.getByRole("region", { name: "今回処方・薬歴確認" });
    // 2026-12-28T15:05:00Z は JST では 2026-12-29 00:05。
    expect(within(centerRegion).getByText(/2026-12-29/)).toBeVisible();
    expect(within(centerRegion).queryByText(/2026-12-28/)).toBeNull();
    expect(within(rightRegion).getByText(/2026-12-29/)).toBeVisible();

    await user.click(within(rightRegion).getByRole("button", { name: "＋新規受付を記録" }));
    const createDialog = await screen.findByRole("dialog", { name: "新規受付を記録" });
    const occurredAtField = within(createDialog).getByLabelText("発生日時");
    await user.clear(occurredAtField);
    await user.type(occurredAtField, "2027-01-15T11:45");
    await user.click(within(createDialog).getByRole("button", { name: "受付を登録" }));
    await waitFor(() => {
      expect(createdRequests).toHaveLength(1);
    });
    expect(createdRequests[0]).toMatchObject({ occurred_at: "2027-01-15T11:45:00+09:00" });
  });

  it("PRレビュー対応: 下書き保存中は入力欄を無効化して追加入力の消失を防ぐ", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    let releaseSave: (() => void) | null = null;
    setupDetailFetch({
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (method === "PUT" && url.includes("/draft")) {
          return new Promise<Response>((resolve) => {
            releaseSave = () =>
              resolve(
                new Response(
                  JSON.stringify(
                    makeEvent({
                      id: LATEST_EVENT.id,
                      publicRef: LATEST_EVENT.public_ref,
                      occurredAt: LATEST_EVENT.occurred_at,
                      draftText: "保存中テスト",
                      version: LATEST_EVENT.version + 1,
                    }),
                  ),
                  { status: 200, headers: { "Content-Type": "application/json" } },
                ),
              );
          });
        }
        if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
          return patientDetailResponse();
        }
        return undefined;
      },
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    await user.click(within(footerBar).getByRole("tab", { name: "問診・薬歴入力" }));
    const centerRegion = screen.getByRole("region", { name: "履歴表示" });
    const textbox = within(centerRegion).getByRole("textbox", { name: "記載内容" });
    await user.clear(textbox);
    await user.type(textbox, "保存中テスト");
    await user.click(within(centerRegion).getByRole("button", { name: "下書きを保存" }));

    await waitFor(() => {
      expect(textbox).toBeDisabled();
    });
    await act(async () => {
      releaseSave?.();
    });
  });

  it("PRレビュー対応: 未入力の確認項目がある下書きは明示確認して acknowledge_missing: true で確定できる", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const baseIncomplete = makeEvent({
      id: "event-incomplete",
      publicRef: "cev_0000000000e1",
      occurredAt: "2027-01-15T10:00:00+09:00",
      draftText: "Sの記載のみ",
      checklist: ["S", "O"],
      version: 2,
    });
    const incompleteEvent = {
      ...baseIncomplete,
      draft: { S: "Sの記載のみ" },
      effective_entries: { S: "Sの記載のみ" },
    };
    const confirmPayloads: Array<Record<string, unknown>> = [];
    setupDetailFetch({
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (method === "POST" && url.includes(`/events/${incompleteEvent.id}/confirm`)) {
          confirmPayloads.push(JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>);
          return new Response(
            JSON.stringify({
              ...incompleteEvent,
              confirmed_at: "2027-01-15T10:30:00+09:00",
              confirmed_by: "staff-1",
              version: 3,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (method === "GET" && url.includes(`/patients/${PATIENT_REF}`)) {
          return patientDetailResponse({
            selectedEvent: incompleteEvent,
            latestEventRef: incompleteEvent.public_ref,
            events: [incompleteEvent],
          });
        }
        return undefined;
      },
    });

    render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const rightRegion = await screen.findByRole("region", { name: "今回処方・薬歴確認" });
    await user.click(within(rightRegion).getByRole("button", { name: "確定プレビュー" }));
    const dialog = await screen.findByRole("dialog", { name: "薬歴確定プレビュー" });
    expect(within(dialog).getByText(/未入力の確認項目があります: O/)).toBeVisible();
    const confirmButton = within(dialog).getByRole("button", { name: "確定を実行" });
    expect(confirmButton).toBeDisabled();

    await user.click(
      within(dialog).getByRole("checkbox", { name: "未入力項目があることを確認して確定する" }),
    );
    expect(confirmButton).toBeEnabled();
    await user.click(confirmButton);

    await waitFor(() => {
      expect(confirmPayloads).toHaveLength(1);
    });
    expect(confirmPayloads[0]).toEqual({ version: 2, acknowledge_missing: true });
  });

  it("PRレビュー対応: 患者切替時に履歴ページ番号を1ページ目へリセットする", async () => {
    const user = userEvent.setup();
    const OTHER_PATIENT_REF = "pat_000000000099";
    const OTHER_EVENT = makeEvent({
      id: "event-other-page1",
      publicRef: "cev_000000000099",
      occurredAt: "2027-01-16T09:00:00+09:00",
      draftText: "切替先の1ページ目メモ",
      version: 1,
    });
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const requestedPages: Array<{ ref: string; page: string | null }> = [];
    setupDetailFetch({
      detailHandler: (url, init) => {
        const method = (init?.method ?? "GET").toUpperCase();
        if (method === "GET" && url.includes("/patients/")) {
          const parsed = new URL(url, "http://localhost");
          const matchedRef = url.includes(OTHER_PATIENT_REF) ? OTHER_PATIENT_REF : PATIENT_REF;
          requestedPages.push({ ref: matchedRef, page: parsed.searchParams.get("page") });
          if (matchedRef === OTHER_PATIENT_REF) {
            return patientDetailResponse({
              profilePublicRef: OTHER_PATIENT_REF,
              fullName: "切替 患者",
              fullNameKana: "キリカエ カンジャ",
              selectedEvent: OTHER_EVENT,
              latestEventRef: OTHER_EVENT.public_ref,
              events: [OTHER_EVENT],
              hasNext: false,
            });
          }
          return patientDetailResponse({ hasNext: true });
        }
        return undefined;
      },
    });

    const { rerender } = render(
      <QueryProvider>
        <PatientDetailContainer patientRef={PATIENT_REF} />
      </QueryProvider>,
    );

    const nextPageButton = await screen.findByRole("button", { name: "次のページへ" });
    await user.click(nextPageButton);
    await waitFor(() => {
      expect(requestedPages.some((item) => item.ref === PATIENT_REF && item.page === "2")).toBe(
        true,
      );
    });

    window.history.replaceState(null, "", `/tenant/patients/${OTHER_PATIENT_REF}?storeId=store-a`);
    rerender(
      <QueryProvider>
        <PatientDetailContainer patientRef={OTHER_PATIENT_REF} />
      </QueryProvider>,
    );

    expect(await screen.findByRole("heading", { level: 1, name: "切替 患者" })).toBeVisible();
    await waitFor(() => {
      expect(
        requestedPages.some((item) => item.ref === OTHER_PATIENT_REF && item.page === "1"),
      ).toBe(true);
    });
    expect(requestedPages.some((item) => item.ref === OTHER_PATIENT_REF && item.page === "2")).toBe(
      false,
    );
  });

  it("レビュー指摘2: 受付切替でも処方監査パネルのページ位置・表示件数を保持し下書きだけ破棄する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", `/tenant/patients/${PATIENT_REF}?storeId=store-a`);
    const requestedAuditUrls: string[] = [];
    setupDetailFetch({
      detailHandler: (url) => {
        if (url.includes("/prescription-audits")) {
          requestedAuditUrls.push(url);
          const parsed = new URL(url, "http://localhost");
          const parsedPage = Number(parsed.searchParams.get("page") ?? "1");
          return Response.json({
            patient_ref: PATIENT_REF,
            items: [
              {
                id: `audit-page-${parsedPage}`,
                reception_ref: PAST_EVENT.public_ref,
                store_id: "store-a",
                store_name: "さくら本店",
                audited_at: "2027-01-10T10:00:00+09:00",
                interaction_status: "no_issue",
                duplication_status: "no_issue",
                contraindication_status: "no_issue",
                confirmation_summary: `ページ${parsedPage}の監査記録`,
                recorded_at: "2027-01-10T10:05:00+09:00",
                inquiries: [],
              },
            ],
            total_count: 2,
            page: parsedPage,
            page_size: Number(parsed.searchParams.get("page_size") ?? "50"),
            has_next: parsedPage === 1,
          });
        }
        if (url.includes(`/patients/${PATIENT_REF}`)) {
          const parsed = new URL(url, "http://localhost");
          if (parsed.searchParams.get("reception_ref") === PAST_EVENT.public_ref) {
            return patientDetailResponse({ selectedEvent: PAST_EVENT });
          }
          return patientDetailResponse({ selectedEvent: LATEST_EVENT });
        }
        return undefined;
      },
    });

    render(
      <QueryProvider>
        <TenantConsoleContext.Provider
          value={{
            currentUser: { ...tenantAuthUser, roles: ["tenant_viewer" as const] },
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
    let footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    let centerRegion = await screen.findByRole("region", { name: "履歴表示" });

    // 最新受付へのURL同期で最新受付の詳細をキャッシュしてから過去受付へ切り替える。
    await waitFor(() => {
      expect(new URLSearchParams(window.location.search).get("receptionId")).toBe(
        LATEST_EVENT.public_ref,
      );
    });
    act(() => {
      window.history.replaceState(
        null,
        "",
        `/tenant/patients/${PATIENT_REF}?storeId=store-a&receptionId=${PAST_EVENT.public_ref}`,
      );
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(await screen.findByText(/過去の受付を閲覧しています/)).toBeVisible();

    footerBar = await screen.findByRole("tablist", { name: "患者詳細機能バー" });
    centerRegion = screen.getByRole("region", { name: "履歴表示" });
    await user.click(within(footerBar).getByRole("tab", { name: "処方監査" }));
    expect(await within(centerRegion).findByText("ページ1の監査記録")).toBeVisible();

    // 表示件数を変更して2ページ目へ進む。
    const pageSizeInput = within(centerRegion).getByLabelText("表示件数");
    await user.clear(pageSizeInput);
    await user.type(pageSizeInput, "10");
    await user.click(within(centerRegion).getByRole("button", { name: "件数を適用" }));
    await user.click(within(centerRegion).getByRole("button", { name: "次のページへ" }));
    expect(await within(centerRegion).findByText("ページ2の監査記録")).toBeVisible();

    // 受付切替前の下書きを入力しておく（切替で破棄されること）。
    await user.type(
      within(centerRegion).getByRole("textbox", { name: "確認内容" }),
      "受付切替前の下書き",
    );

    // 右カラムの「最新の受付に戻る」で受付を切り替える（処方監査タブのまま）。
    const urlCountBeforeSwitch = requestedAuditUrls.length;
    const rightRegion = screen.getByRole("region", { name: "今回処方・薬歴確認" });
    await user.click(within(rightRegion).getByRole("button", { name: "最新の受付に戻る" }));

    expect(await screen.findByText("ページ2の監査記録")).toBeVisible();
    const urlsAfterSwitch = requestedAuditUrls.slice(urlCountBeforeSwitch);
    expect(
      urlsAfterSwitch.every((url) => url.includes("page=2") && url.includes("page_size=10")),
    ).toBe(true);
    expect(screen.getByLabelText("表示件数")).toHaveValue("10");
    expect(screen.getByRole("textbox", { name: "確認内容" })).toHaveValue("");
  });
});
