import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { useInvalidateAppQueries } from "@/shared/lib/query/useAppQuery";
import { MedicationHistoryContainer } from "./MedicationHistoryContainer";
import { MedicationHistoryWorkspace } from "./MedicationHistoryWorkspace";
import type { CareEvent, CareEventLink, MedicationRevision } from "./schemas";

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
  login_id: "admin",
  display_name: "法人 管理者",
  affiliation_type: "tenant" as const,
  tenant_id: "corp-a",
  roles: ["tenant_admin"],
  status: "active" as const,
  must_change_password: false,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

function medicationStoreLanding({
  accessMode = "full",
  additionalStores = [],
  permissions = [
    "medication_history_read",
    "medication_history_write",
    "medication_history_confirm",
  ],
}: {
  accessMode?: "full" | "read_only";
  additionalStores?: Array<{
    id: string;
    name: string;
    access_mode: "full" | "read_only";
    permissions: string[];
  }>;
  permissions?: string[];
} = {}) {
  return Response.json({
    admin_tier: "corporation_admin",
    is_corporation_admin: true,
    recommended_route: "/tenant",
    empty_state_kind: "none",
    stores: [
      { id: "store-a", name: "さくら本店", access_mode: accessMode, permissions },
      ...additionalStores,
    ].map((store) => ({
      ...store,
      business_status: store.access_mode === "full" ? "open" : "suspended",
      closed_store_view_enabled: store.access_mode === "read_only",
      is_store_admin: false,
    })),
  });
}

function patientSearchResponse(patientId = "patient-1") {
  return Response.json({
    total_count: 1,
    has_more: false,
    items: [
      {
        patient_id: patientId,
        patient: {
          full_name: "山田 太郎",
          full_name_kana: "ヤマダ タロウ",
          birth_date: "1990-01-15",
          age: 37,
          sex: "male",
          last_visit_date: "2026-01-01",
        },
        latest_event_at: "2026-01-01T10:00:00+09:00",
        latest_store_name: "さくら本店",
      },
    ],
  });
}

async function selectPatientByName(user: ReturnType<typeof userEvent.setup>, query = "山田") {
  await user.click(await screen.findByRole("tab", { name: "患者氏名検索" }));
  const panel = screen.getByRole("tabpanel", { name: "患者氏名検索" });
  const input = within(panel).getByRole("textbox", { name: /患者氏名/ });
  await user.clear(input);
  await user.type(input, query);
  await user.click(within(panel).getByRole("button", { name: "患者を検索" }));
  await user.click(await within(panel).findByRole("button", { name: "選択" }));
}

function baseEvent(overrides: Partial<CareEvent> = {}): CareEvent {
  return {
    id: "event-1",
    store_id: "store-a",
    event_type_id: "prescription",
    event_type_name: "処方箋受付",
    occurred_at: "2026-01-01T10:00:00+09:00",
    version: 3,
    settings: {
      corporation_version: null,
      store_version: null,
      checklist: [],
      nsips_change_policy: "reopen",
    },
    draft: { SOAP: "腹痛あり" },
    author_id: "pharmacist-1",
    confirmed_by: "pharmacist-1",
    confirmed_at: "2026-01-01T11:00:00+09:00",
    draft_on_behalf_of_user_id: null,
    nsips_receipt_version: null,
    reopen_pending: false,
    nsips_change_visible: false,
    ...overrides,
  };
}

function baseRevision(overrides: Partial<MedicationRevision> = {}): MedicationRevision {
  return {
    id: "revision-1",
    event_id: "event-1",
    store_id: "store-a",
    author_id: "pharmacist-1",
    kind: "correction",
    reason: "聞き取り内容の誤りを訂正する",
    before_entries: { SOAP: "腹痛あり" },
    entries: { SOAP: "腹痛と吐き気あり" },
    recorded_at: "2026-01-02T09:00:00+09:00",
    base_event_version: 3,
    confirmed_by: null,
    confirmed_at: null,
    ...overrides,
  };
}

function baseLink(overrides: Partial<CareEventLink> = {}): CareEventLink {
  return {
    id: "link-1",
    source_event_id: "event-1",
    target_event_id: "event-2",
    relation_type: "related",
    registered_by: "pharmacist-1",
    registered_at: "2026-01-03T09:00:00+09:00",
    ...overrides,
  };
}

function renderWorkspace(
  overrides: Partial<Parameters<typeof MedicationHistoryWorkspace>[0]> = {},
) {
  const handlers = {
    onSelectEvent: vi.fn<(eventId: string) => void>(),
    onRecordDraft: vi.fn<(eventId: string, version: number, text: string) => void>(),
    onConfirm: vi.fn<(eventId: string, version: number) => void>(),
    onCreateRevision:
      vi.fn<
        (eventId: string, version: number, kind: string, text: string, reason: string) => void
      >(),
    onConfirmRevision: vi.fn<(eventId: string, revisionId: string) => void>(),
    onRecordNsipsChange:
      vi.fn<(eventId: string, receiptVersion: number, baseVersion: number) => void>(),
    onReconfirmNsips:
      vi.fn<(eventId: string, receiptVersion: number, baseVersion: number) => void>(),
    onRegisterLink: vi.fn<(sourceEventId: string, targetEventId: string) => void>(),
    onHandover: vi.fn<(sourceEventId: string, receivingStoreId: string) => void>(),
  };
  render(
    <MedicationHistoryWorkspace
      selectionContextKey="store-a:patient-1"
      canWrite
      canConfirm
      canLink
      handoverStores={[{ value: "store-b", label: "さくら支店" }]}
      events={[baseEvent(), baseEvent({ id: "event-2", confirmed_at: null })]}
      selectedEventId="event-1"
      revisions={[baseRevision()]}
      links={[baseLink()]}
      isLoading={false}
      operationError={null}
      isWorking={false}
      {...handlers}
      {...overrides}
    />,
  );
  return handlers;
}

function InvalidateMedicationHistoryButton({
  onReady,
}: {
  onReady: (invalidate: () => Promise<void>) => void;
}) {
  const invalidate = useInvalidateAppQueries();
  useEffect(() => {
    onReady(() => invalidate(["medication-history"]));
  }, [invalidate, onReady]);
  return null;
}

describe("MedicationHistoryWorkspace", () => {
  it("記載権限のみでは下書きと訂正を作成でき、確定は表示しない", () => {
    renderWorkspace({ canWrite: true, canConfirm: false });
    expect(screen.getByRole("button", { name: "下書きを保存" })).toBeVisible();
    expect(screen.getByRole("button", { name: "追記・訂正を作成" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "確定する" })).toBeNull();
    expect(screen.queryByRole("button", { name: "追記・訂正を確定" })).toBeNull();
  });

  it("下書き保存と確定を版付きで呼び出す", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace();

    await user.clear(screen.getByRole("textbox", { name: "記載内容" }));
    await user.type(screen.getByRole("textbox", { name: "記載内容" }), "吐き気あり");
    await user.click(screen.getByRole("button", { name: "下書きを保存" }));
    expect(handlers.onRecordDraft).toHaveBeenCalledWith("event-1", 3, "吐き気あり");

    await user.click(screen.getByRole("button", { name: "確定する" }));
    expect(handlers.onConfirm).toHaveBeenCalledWith("event-1", 3);
  });

  it("記載不足の確認から記載に戻る操作を通知する", async () => {
    const user = userEvent.setup();
    const onCancelMissingConfirm = vi.fn();
    renderWorkspace({
      missingItemsConfirmation: true,
      onCancelMissingConfirm,
    });

    const dialog = await screen.findByRole("dialog", { name: "記載不足の確認" });
    expect(
      within(dialog).getByText("必須の記載項目に不足があります。内容を確認してください。"),
    ).toBeVisible();
    await user.click(within(dialog).getByRole("button", { name: "記載に戻る" }));
    expect(onCancelMissingConfirm).toHaveBeenCalledOnce();
  });

  it("記載不足を確認した操作で確定を通知する", async () => {
    const user = userEvent.setup();
    const onConfirmMissing = vi.fn();
    renderWorkspace({ missingItemsConfirmation: true, onConfirmMissing });
    await user.click(screen.getByRole("button", { name: "確定する" }));
    const dialog = await screen.findByRole("dialog", { name: "記載不足の確認" });
    await user.click(within(dialog).getByRole("button", { name: "不足を確認して確定する" }));
    expect(onConfirmMissing).toHaveBeenCalledOnce();
  });

  it("SOAPが無い下書きではplaceholderに別項目を表示しない", () => {
    renderWorkspace({
      events: [baseEvent({ id: "event-1", confirmed_at: null, draft: { 残薬: "残り7日分" } })],
    });
    expect(screen.getByRole("textbox", { name: "記載内容" })).toHaveAttribute("placeholder", "");
  });

  it("SOAPがある下書きではplaceholderにSOAPのみを表示する", () => {
    renderWorkspace({
      events: [
        baseEvent({
          id: "event-1",
          confirmed_at: null,
          draft: { SOAP: "腹痛あり", 残薬: "残り7日分" },
        }),
      ],
    });
    expect(screen.getByRole("textbox", { name: "記載内容" })).toHaveAttribute(
      "placeholder",
      "腹痛あり",
    );
  });

  it("確定後の追記・訂正を抹消相当の前後表示とともに確定できる", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace({
      revisions: [
        baseRevision(),
        baseRevision({
          id: "revision-2",
          confirmed_by: "pharmacist-1",
          confirmed_at: "2026-01-02T10:00:00+09:00",
        }),
      ],
    });

    expect(screen.getAllByText("訂正前: 腹痛あり")).toHaveLength(2);
    expect(screen.getAllByText("訂正後: 腹痛と吐き気あり")).toHaveLength(2);

    const unconfirmed = screen.getAllByRole("button", { name: "追記・訂正を確定" });
    expect(unconfirmed).toHaveLength(1);
    const [unconfirmedButton] = unconfirmed;
    if (!unconfirmedButton) throw new Error("追記・訂正を確定ボタンがありません");
    await user.click(unconfirmedButton);
    expect(handlers.onConfirmRevision).toHaveBeenCalledWith("event-1", "revision-1");

    await user.type(screen.getByRole("textbox", { name: "追記・訂正の内容" }), "発熱あり");
    await user.type(screen.getByRole("textbox", { name: "追記・訂正の理由" }), "聞き取りの追加");
    await user.click(screen.getByRole("button", { name: "追記・訂正を作成" }));
    expect(handlers.onCreateRevision).toHaveBeenCalledWith(
      "event-1",
      3,
      "correction",
      "発熱あり",
      "聞き取りの追加",
    );
  });

  it("NSIPS差分確認・関連登録・店舗間引継ぎを呼び出す", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace({
      events: [baseEvent({ reopen_pending: true, nsips_receipt_version: 1 })],
    });

    const detail = screen.getByRole("region", { name: "NSIPS差分確認と再完了" });
    await user.clear(within(detail).getByRole("textbox", { name: "確認するNSIPS受信版" }));
    await user.type(within(detail).getByRole("textbox", { name: "確認するNSIPS受信版" }), "2");
    await user.click(screen.getByRole("button", { name: "NSIPS変更を反映" }));
    expect(handlers.onRecordNsipsChange).toHaveBeenCalledWith("event-1", 2, 3);
    await user.click(screen.getByRole("button", { name: "差分確認で再完了" }));
    expect(handlers.onReconfirmNsips).toHaveBeenCalledWith("event-1", 2, 3);

    expect(screen.getByText("event-1 → event-2（related）")).toBeVisible();
    await user.type(screen.getByRole("textbox", { name: "関連先イベントID" }), "event-3");
    await user.click(screen.getByRole("button", { name: "関連を登録" }));
    expect(handlers.onRegisterLink).toHaveBeenCalledWith("event-1", "event-3");

    await user.click(screen.getByRole("combobox", { name: "引継ぎ先店舗" }));
    await user.click(await screen.findByRole("option", { name: "さくら支店" }));
    await user.click(screen.getByRole("button", { name: "引継ぐ" }));
    expect(handlers.onHandover).toHaveBeenCalledWith("event-1", "store-b");
  });

  it("操作エラーをアラートで表示する", () => {
    renderWorkspace({ operationError: "薬歴の版が更新されています。" });

    expect(screen.getByRole("alert")).toHaveTextContent("薬歴の版が更新されています。");
  });

  it("AC-01: イベント切替および患者切替時に入力内容が初期化される", async () => {
    const user = userEvent.setup();
    const events = [baseEvent(), baseEvent({ id: "event-2" })];
    const baseProps = {
      selectionContextKey: "store-a:patient-1",
      canWrite: true,
      canConfirm: true,
      canLink: true,
      handoverStores: [{ value: "store-b", label: "さくら支店" }],
      events,
      selectedEventId: "event-1",
      revisions: [baseRevision()],
      links: [baseLink()],
      isLoading: false,
      operationError: null,
      isWorking: false,
      onSelectEvent: vi.fn(),
      onRecordDraft: vi.fn(),
      onConfirm: vi.fn(),
      onCreateRevision: vi.fn(),
      onConfirmRevision: vi.fn(),
      onRecordNsipsChange: vi.fn(),
      onReconfirmNsips: vi.fn(),
      onRegisterLink: vi.fn(),
      onHandover: vi.fn(),
    };
    const { rerender } = render(<MedicationHistoryWorkspace {...baseProps} />);

    await user.type(screen.getByRole("textbox", { name: "記載内容" }), "イベント1の下書き");
    await user.click(screen.getByRole("combobox", { name: "追記・訂正の種別" }));
    await user.click(await screen.findByRole("option", { name: "追記" }));
    await user.type(screen.getByRole("textbox", { name: "追記・訂正の内容" }), "追記テスト");
    await user.type(screen.getByRole("textbox", { name: "追記・訂正の理由" }), "理由テスト");
    await user.type(screen.getByRole("textbox", { name: "確認するNSIPS受信版" }), "abc");
    await user.click(screen.getByRole("button", { name: "NSIPS変更を反映" }));
    expect(screen.getByText("確認するNSIPS受信版は1以上の整数で入力してください。")).toBeVisible();
    await user.type(screen.getByRole("textbox", { name: "関連先イベントID" }), "event-99");
    await user.click(screen.getByRole("combobox", { name: "引継ぎ先店舗" }));
    await user.click(await screen.findByRole("option", { name: "さくら支店" }));

    // 別イベントへ切り替えると全入力欄・種別・バリデーションエラーが初期化される。
    rerender(<MedicationHistoryWorkspace {...baseProps} selectedEventId="event-2" />);
    expect(screen.getByRole("textbox", { name: "記載内容" })).toHaveValue("");
    expect(screen.getByRole("combobox", { name: "追記・訂正の種別" })).toHaveTextContent("訂正");
    expect(screen.getByRole("textbox", { name: "追記・訂正の内容" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "追記・訂正の理由" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "確認するNSIPS受信版" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "確認するNSIPS受信版" })).not.toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(
      screen.getByRole("textbox", { name: "確認するNSIPS受信版" }),
    ).not.toHaveAccessibleDescription("確認するNSIPS受信版は1以上の整数で入力してください。");
    expect(screen.getByRole("textbox", { name: "関連先イベントID" })).toHaveValue("");
    expect(screen.getByRole("combobox", { name: "引継ぎ先店舗" })).not.toHaveTextContent(
      "さくら支店",
    );

    // 別患者（selectionContextKey 変更）でも入力欄が初期化される。
    await user.type(screen.getByRole("textbox", { name: "記載内容" }), "患者1の下書き");
    rerender(
      <MedicationHistoryWorkspace
        {...baseProps}
        selectionContextKey="store-a:patient-2"
        selectedEventId="event-2"
      />,
    );
    expect(screen.getByRole("textbox", { name: "記載内容" })).toHaveValue("");
  });

  it("AC-03: NSIPS受信版が空文字・0・非数値のときはAPIを呼ばずバリデーションエラーを表示する", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace({
      events: [baseEvent({ reopen_pending: true, nsips_receipt_version: 1 })],
    });
    const detail = screen.getByRole("region", { name: "NSIPS差分確認と再完了" });
    const versionInput = within(detail).getByRole("textbox", { name: "確認するNSIPS受信版" });

    for (const invalid of ["", "0", "-1", "abc", "1.5"]) {
      await user.clear(versionInput);
      if (invalid !== "") {
        await user.type(versionInput, invalid);
      }
      await user.click(screen.getByRole("button", { name: "NSIPS変更を反映" }));
      await user.click(screen.getByRole("button", { name: "差分確認で再完了" }));
      expect(versionInput).toHaveAttribute("aria-invalid", "true");
      expect(versionInput).toHaveAccessibleDescription(
        "確認するNSIPS受信版は1以上の整数で入力してください。",
      );
    }
    expect(handlers.onRecordNsipsChange).not.toHaveBeenCalled();
    expect(handlers.onReconfirmNsips).not.toHaveBeenCalled();
  });
});

function RefreshHistory() {
  const invalidate = useInvalidateAppQueries();
  return (
    <button type="button" onClick={() => invalidate(["medication-history"])}>
      薬歴を再取得
    </button>
  );
}

function emptyDailyEventsResponse() {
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

describe("MedicationHistoryContainer", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    window.history.replaceState(null, "", window.location.pathname);
  });

  it.each(["outside-store", "store-without-read"])(
    "権限外の店舗 %s をURLで指定すると保護された薬歴を検索できない",
    async (storeId) => {
      window.history.replaceState(null, "", `?storeId=${storeId}`);
      let protectedRequests = 0;
      vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
        const url =
          typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
        if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
        if (url.endsWith("/api/tenant/stores"))
          return medicationStoreLanding({
            additionalStores: [
              {
                id: "store-without-read",
                name: "薬歴閲覧権限のない店舗",
                access_mode: "full",
                permissions: [],
              },
            ],
          });
        protectedRequests += 1;
        return Response.json({ events: [baseEvent()], allergies: [], adverse_reactions: [] });
      });
      render(
        <QueryProvider>
          <MedicationHistoryContainer />
        </QueryProvider>,
      );

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "指定された店舗の薬歴を閲覧できません",
      );
      expect(screen.queryByRole("tab", { name: "患者氏名検索" })).toBeNull();
      expect(protectedRequests).toBe(0);
    },
  );

  it("閲覧専用店舗では薬歴と訂正結果を閲覧でき、編集・確定操作を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores"))
        return medicationStoreLanding({ accessMode: "read_only" });
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) return patientSearchResponse("patient-1");
      if (url.includes("/patient-history")) {
        return Response.json({ events: [baseEvent()], allergies: [], adverse_reactions: [] });
      }
      if (url.includes("/revisions")) return Response.json([baseRevision()]);
      return Response.json([]);
    });
    render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    await selectPatientByName(user);
    await user.click(await screen.findByRole("button", { name: /処方箋受付/ }));
    expect(await screen.findByText("訂正後: 腹痛と吐き気あり")).toBeVisible();
    expect(screen.getByText("腹痛あり", { exact: true })).toBeVisible();
    for (const name of [
      "下書きを保存",
      "確定する",
      "追記・訂正を作成",
      "追記・訂正を確定",
      "NSIPS変更を反映",
      "差分確認で再完了",
      "関連を登録",
      "引継ぐ",
    ]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
  });

  it("休止店舗の確定済み薬歴を閲覧しながら書き込み可能な別店舗へ引き継ぐ", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    const handoverRequests: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) {
        return medicationStoreLanding({
          accessMode: "read_only",
          permissions: ["medication_history_read"],
          additionalStores: [
            {
              id: "store-b",
              name: "さくら支店",
              access_mode: "full",
              permissions: ["medication_history_write"],
            },
          ],
        });
      }
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) return patientSearchResponse("patient-1");
      if (url.includes("/patient-history")) {
        return Response.json({ events: [baseEvent()], allergies: [], adverse_reactions: [] });
      }
      if (url.endsWith("/stores/store-b/follow-up-handovers")) {
        handoverRequests.push(JSON.parse(String(init?.body)));
        return Response.json({ code: "DENIED", detail: "テスト用の状態拒否" }, { status: 422 });
      }
      return Response.json([]);
    });
    render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    await selectPatientByName(user);
    await user.click(await screen.findByRole("button", { name: /処方箋受付/ }));
    expect(screen.queryByRole("button", { name: "下書きを保存" })).toBeNull();
    expect(screen.queryByRole("button", { name: "確定する" })).toBeNull();

    await user.click(screen.getByRole("combobox", { name: "引継ぎ先店舗" }));
    await user.click(await screen.findByRole("option", { name: "さくら支店" }));
    await user.click(screen.getByRole("button", { name: "引継ぐ" }));
    await waitFor(() => expect(handoverRequests).toHaveLength(1));
    expect(handoverRequests[0]).toMatchObject({ source_event_id: "event-1" });
  });

  it("他店の薬歴は編集せず、操作権限のある自店舗へ関連付けと引継ぎができる", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    const recorded: Array<{ url: string; body: unknown }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores"))
        return medicationStoreLanding({
          additionalStores: [
            {
              id: "store-other",
              name: "記録元店舗",
              access_mode: "full",
              permissions: ["medication_history_read", "medication_history_write"],
            },
            {
              id: "store-only-read",
              name: "記載権限のない店舗",
              access_mode: "full",
              permissions: ["medication_history_read"],
            },
            {
              id: "store-suspended",
              name: "休止店舗",
              access_mode: "read_only",
              permissions: ["medication_history_read", "medication_history_write"],
            },
          ],
        });
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) return patientSearchResponse("patient-1");
      if (url.includes("/patient-history")) {
        return Response.json({
          events: [baseEvent({ store_id: "store-other", id: "outside-event" })],
          allergies: [],
          adverse_reactions: [],
        });
      }
      if (init?.method?.toUpperCase() === "POST") {
        recorded.push({ url, body: JSON.parse(String(init.body)) });
        return Response.json({ code: "DENIED", detail: "テスト用の状態拒否" }, { status: 422 });
      }
      return Response.json([]);
    });
    render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    await selectPatientByName(user);
    await user.click(await screen.findByRole("button", { name: /処方箋受付/ }));
    expect(screen.queryByRole("button", { name: "下書きを保存" })).toBeNull();
    expect(screen.queryByRole("button", { name: "確定する" })).toBeNull();
    await user.type(screen.getByRole("textbox", { name: "関連先イベントID" }), "target-event");
    await user.click(screen.getByRole("button", { name: "関連を登録" }));
    await waitFor(() => expect(recorded[0]?.url).toContain("/stores/store-a/event-links"));
    expect(recorded[0]?.body).toMatchObject({
      source_event_id: "outside-event",
      target_event_id: "target-event",
    });
    await screen.findByText("テスト用の状態拒否");

    await user.click(screen.getByRole("combobox", { name: "引継ぎ先店舗" }));
    for (const name of ["記録元店舗", "記載権限のない店舗", "休止店舗"]) {
      expect(screen.queryByRole("option", { name })).toBeNull();
    }
    await user.click(await screen.findByRole("option", { name: "さくら本店" }));
    await user.click(screen.getByRole("button", { name: "引継ぐ" }));
    await waitFor(() => expect(recorded[1]?.url).toContain("/stores/store-a/follow-up-handovers"));
    expect(recorded[1]?.body).toMatchObject({ source_event_id: "outside-event" });
  });

  it("再取得が403で拒否されるとキャッシュ済み薬歴を表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    let readCount = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return medicationStoreLanding();
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) return patientSearchResponse("patient-1");
      if (url.includes("/patient-history")) {
        readCount += 1;
        if (readCount >= 2) {
          return Response.json(
            { code: "FORBIDDEN", detail: "薬歴を閲覧できません。" },
            { status: 403 },
          );
        }
        return Response.json({ events: [baseEvent()], allergies: [], adverse_reactions: [] });
      }
      return Response.json([]);
    });
    render(
      <QueryProvider>
        <MedicationHistoryContainer />
        <RefreshHistory />
      </QueryProvider>,
    );

    await selectPatientByName(user);
    await user.click(await screen.findByRole("button", { name: /処方箋受付/ }));
    await user.click(screen.getByRole("button", { name: "薬歴を再取得" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("薬歴を閲覧できません。");
    expect(screen.queryByRole("button", { name: /処方箋受付/ })).toBeNull();
    expect(screen.queryByRole("textbox", { name: "記載内容" })).toBeNull();
  });

  it("店舗を切り替えた後に旧店舗の更新が失敗しても新店舗には表示しない", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    const deferred = Promise.withResolvers<Response>();
    const started = Promise.withResolvers<void>();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores"))
        return medicationStoreLanding({
          additionalStores: [
            {
              id: "store-b",
              name: "さくら支店",
              access_mode: "full",
              permissions: ["medication_history_read"],
            },
          ],
        });
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) {
        return patientSearchResponse(url.includes("/store-b/") ? "patient-2" : "patient-1");
      }
      if (url.includes("/patient-history")) {
        const storeId = url.includes("/store-b/") ? "store-b" : "store-a";
        return Response.json({
          events: [baseEvent({ store_id: storeId, event_type_name: storeId })],
          allergies: [],
          adverse_reactions: [],
        });
      }
      if (url.includes("/draft")) {
        started.resolve();
        return deferred.promise;
      }
      return Response.json([]);
    });
    const view = (
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>
    );
    const rendered = render(view);
    await selectPatientByName(user);
    await user.click(await screen.findByRole("button", { name: /store-a/ }));
    await user.click(screen.getByRole("button", { name: "下書きを保存" }));
    await started.promise;

    window.history.replaceState(null, "", "?storeId=store-b");
    rendered.rerender(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );
    await selectPatientByName(user);
    expect(await screen.findByRole("button", { name: /store-b/ })).toBeVisible();
    await act(async () => {
      deferred.resolve(
        Response.json({ code: "CONFLICT", detail: "旧店舗の更新エラー" }, { status: 409 }),
      );
      await deferred.promise;
    });
    expect(screen.queryByRole("button", { name: /store-a/ })).toBeNull();
    expect(screen.queryByText("旧店舗の更新エラー")).toBeNull();
  });

  it("AC-02: mutation 失敗後に別 mutation を実行・成功させると古いエラー表示が消える", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    let confirmCompleted = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      if (url.endsWith("/api/tenant/stores")) return medicationStoreLanding();
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) return patientSearchResponse("patient-1");
      if (url.includes("/patient-history")) {
        return Response.json({
          allergies: [],
          adverse_reactions: [],
          events: [baseEvent()],
        });
      }
      if (url.includes("/revisions")) {
        return Response.json([]);
      }
      if (url.includes("/links")) {
        return Response.json([]);
      }
      if (url.includes("/draft") && method === "PUT") {
        return Response.json(
          { error: { code: "CONFLICT", message: "下書き保存に失敗しました。" } },
          { status: 409 },
        );
      }
      if (url.includes("/confirm") && method === "POST") {
        confirmCompleted = true;
        return Response.json({ id: "event-1", version: 4 });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    await selectPatientByName(user);

    const eventButton = await screen.findByRole("button", { name: /処方箋受付/ });
    await user.click(eventButton);

    // 1つ目の mutation（下書き保存）が失敗し、エラーが表示される。
    await user.click(screen.getByRole("button", { name: "下書きを保存" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 409");

    // 2つ目の mutation（確定）が完了すると、1つ目のエラー表示が消える。
    await user.click(screen.getByRole("button", { name: "確定する" }));
    await waitFor(() => {
      expect(confirmCompleted).toBe(true);
      expect(screen.queryByRole("alert")).toBeNull();
    });
  });

  it("AC-01: 記載不足は確認なしで確定せず、明示操作のときだけ再送する", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    const confirmPayloads: unknown[] = [];
    let eventVersion = 3;
    let patientHistoryReads = 0;
    let invalidateMedicationHistory: (() => Promise<void>) | null = null;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
      if (url.endsWith("/api/tenant/stores")) return medicationStoreLanding();
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) return patientSearchResponse("patient-1");
      if (url.includes("/patient-history")) {
        patientHistoryReads += 1;
        return Response.json({
          allergies: [],
          adverse_reactions: [],
          events: [baseEvent({ confirmed_at: null, version: eventVersion })],
        });
      }
      if (url.includes("/revisions") || url.includes("/links")) return Response.json([]);
      if (url.includes("/confirm") && method === "POST") {
        confirmPayloads.push(JSON.parse(String(init?.body)));
        if (confirmPayloads.length === 1 || confirmPayloads.length === 2) {
          return Response.json(
            { code: "CARE_CHECK_ITEMS_MISSING", detail: "記載項目に不足があります。" },
            { status: 409 },
          );
        }
        return Response.json({ id: "event-1", version: 4 });
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <>
          <MedicationHistoryContainer />
          <InvalidateMedicationHistoryButton
            onReady={(invalidate) => {
              invalidateMedicationHistory = invalidate;
            }}
          />
        </>
      </QueryProvider>,
    );
    await selectPatientByName(user);
    await user.click(await screen.findByRole("button", { name: /処方箋受付/ }));

    await user.click(screen.getByRole("button", { name: "確定する" }));
    const firstDialog = await screen.findByRole("dialog", { name: "記載不足の確認" });
    expect(confirmPayloads[0]).toEqual({ version: 3, acknowledge_missing: false });
    await user.click(within(firstDialog).getByRole("button", { name: "記載に戻る" }));
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "記載不足の確認" })).toBeNull(),
    );
    expect(confirmPayloads).toHaveLength(1);

    await user.click(screen.getByRole("button", { name: "確定する" }));
    const secondDialog = await screen.findByRole("dialog", { name: "記載不足の確認" });
    eventVersion = 4;
    if (!invalidateMedicationHistory) throw new Error("履歴再取得関数が設定されていません。");
    await act(async () => invalidateMedicationHistory?.());
    await waitFor(() => expect(patientHistoryReads).toBeGreaterThan(1));
    await user.click(within(secondDialog).getByRole("button", { name: "不足を確認して確定する" }));
    await waitFor(() => expect(confirmPayloads).toHaveLength(3));
    expect(confirmPayloads[1]).toEqual({ version: 3, acknowledge_missing: false });
    expect(confirmPayloads[2]).toEqual({ version: 3, acknowledge_missing: true });
    expect(screen.queryByRole("dialog", { name: "記載不足の確認" })).toBeNull();
  });

  it("mutation 実行中は検索ボタンとイベント選択ボタンが無効化される", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "?storeId=store-a");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
      if (url.endsWith("/api/tenant/stores")) return medicationStoreLanding();
      if (url.includes("/daily-events")) return emptyDailyEventsResponse();
      if (url.includes("/patients/search")) return patientSearchResponse("patient-1");
      if (url.includes("/patient-history")) {
        return Response.json({
          allergies: [],
          adverse_reactions: [],
          events: [baseEvent(), baseEvent({ id: "event-2" })],
        });
      }
      if (url.includes("/draft") && method === "PUT") {
        return new Promise(() => {});
      }
      return Response.json([]);
    });

    render(
      <QueryProvider>
        <MedicationHistoryContainer />
      </QueryProvider>,
    );

    await selectPatientByName(user);

    const eventButtons = await screen.findAllByRole("button", { name: /処方箋受付/ });
    await user.click(eventButtons[0] as HTMLElement);
    await user.click(screen.getByRole("button", { name: "下書きを保存" }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "患者を検索" })).toBeDisabled();
      expect(eventButtons[1]).toBeDisabled();
    });
  });
});

function renderComparisonHistory({
  denied = false,
  accessMode = "full",
  permissions,
}: {
  denied?: boolean;
  accessMode?: "full" | "read_only";
  permissions?: string[];
} = {}) {
  const events = Array.from({ length: 4 }, (_, index) =>
    baseEvent({
      id: `comparison-private-${index}`,
      event_type_name: `比較記録${index + 1}`,
      store_name: "記録元薬局",
      confirmed_at: index === 3 ? null : "2026-01-01T11:00:00+09:00",
      draft: { SOAP: `比較本文${index + 1}` },
    }),
  );
  const currentMedications = [{ brand_name: "追加併用薬", generic_name: "", ingredient_name: "" }];
  const snapshot = {
    allergies: ["削除された項目", "共通項目"],
    adverse_reactions: ["眠気"],
    concomitant_medications: [{ brand_name: "旧併用薬", generic_name: "", ingredient_name: "" }],
    has_ongoing_precaution: true,
    captured_at: "2026-01-01T11:00:00+09:00",
  };
  let order = "newest_first";
  const effectivePermissions = permissions ?? (denied ? ["medication_history_read"] : undefined);
  const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (url.endsWith("/api/auth/me")) return Response.json(tenantAuthUser);
    if (url.endsWith("/api/tenant/stores")) {
      return effectivePermissions || accessMode !== "full"
        ? medicationStoreLanding({ accessMode, permissions: effectivePermissions })
        : medicationStoreLanding();
    }
    if (url.includes("/daily-events")) return emptyDailyEventsResponse();
    if (url.includes("/patients/search"))
      return patientSearchResponse("comparison-private-patient");
    if (url.endsWith("/settings/personal")) {
      if (denied) return Response.json({ code: "FORBIDDEN", message: "権限なし" }, { status: 403 });
      if (init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as { history_order: string };
        order = body.history_order;
      }
      return Response.json({ history_order: order });
    }
    if (url.includes("/patient-history")) {
      const records = events.map((event, index) => ({
        ...event,
        clinical_profile_snapshot:
          index === 0
            ? snapshot
            : index === 1
              ? {
                  ...snapshot,
                  allergies: ["追加された項目", "共通項目"],
                  adverse_reactions: ["発疹"],
                  concomitant_medications: currentMedications,
                  has_ongoing_precaution: false,
                }
              : null,
      }));
      return Response.json({
        events: order === "oldest_first" ? records.reverse() : records,
        allergies: ["追加された項目", "共通項目"],
        adverse_reactions: ["発疹"],
        concomitant_medications: currentMedications,
        has_ongoing_precaution: false,
        history_order: order,
      });
    }
    return Response.json([]);
  });
  window.history.replaceState(null, "", "?storeId=store-a");
  const rendered = render(
    <QueryProvider>
      <MedicationHistoryContainer />
    </QueryProvider>,
  );
  return { ...rendered, fetchMock };
}

describe("店舗横断履歴の比較", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    window.history.replaceState(null, "", window.location.pathname);
  });

  it("患者選択後の表示順切替を保存し履歴を再取得する", async () => {
    const user = userEvent.setup();
    const { fetchMock } = renderComparisonHistory();
    await screen.findByRole("tab", { name: "患者氏名検索" });
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("/settings/personal"))).toBe(
      false,
    );
    await selectPatientByName(user);
    await user.click(await screen.findByRole("button", { name: "古い順" }));
    const list = screen.getByRole("region", { name: "薬歴イベントの一覧" });
    await waitFor(() => {
      expect(within(list).getAllByRole("button", { name: /^比較記録/ })[0]).toHaveTextContent(
        "比較記録4",
      );
    });
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/settings/personal"),
      expect.objectContaining({
        method: "PUT",
        body: JSON.stringify({ history_order: "oldest_first" }),
      }),
    );
  });

  it("個人設定が403でも履歴を閲覧できる", async () => {
    const user = userEvent.setup();
    renderComparisonHistory({ denied: true });
    await selectPatientByName(user);
    expect(await screen.findByText(/表示順を変更する権限がありません/)).toBeVisible();
    expect(screen.getByRole("button", { name: "古い順" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: /^比較記録1/ }));
    expect(await screen.findByText("比較本文1", { exact: true })).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("閲覧専用店舗では個人設定が200でも表示順変更を無効化し比較と差分閲覧は利用できる", async () => {
    const user = userEvent.setup();
    renderComparisonHistory({
      accessMode: "read_only",
      permissions: ["medication_history_read"],
    });
    await selectPatientByName(user);
    await screen.findByRole("button", { name: /^比較記録1/ });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "新しい順" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "古い順" })).toBeDisabled();
    });
    expect(screen.queryByText(/表示順を変更する権限がありません/)).toBeNull();
    const add = screen.getAllByRole("button", { name: "比較に追加" });
    await user.click(add[0] as HTMLElement);
    const comparison = screen.getByRole("region", { name: "履歴の並列比較" });
    expect(within(comparison).getByText("比較本文1")).toBeVisible();
    await user.click(screen.getByRole("button", { name: /^比較記録1/ }));
    const diff = screen.getByRole("region", { name: "指導当時の頭書きとの差分" });
    expect(within(diff).getByText("追加: 追加された項目")).toBeVisible();
  });

  it("代行入力イベント選択時は内部ユーザーIDを露出せず代行入力ありのみ表示する", async () => {
    const secretProxyUserId = "secret-proxy-user-id";
    const { container } = render(
      <MedicationHistoryWorkspace
        selectionContextKey="store-a:patient-1"
        canWrite={false}
        canConfirm={false}
        canLink={false}
        handoverStores={[]}
        events={[baseEvent({ draft_on_behalf_of_user_id: secretProxyUserId })]}
        selectedEventId="event-1"
        revisions={[]}
        links={[]}
        isLoading={false}
        operationError={null}
        isWorking={false}
        onSelectEvent={vi.fn()}
        onRecordDraft={vi.fn()}
        onConfirm={vi.fn()}
        onCreateRevision={vi.fn()}
        onConfirmRevision={vi.fn()}
        onRecordNsipsChange={vi.fn()}
        onReconfirmNsips={vi.fn()}
        onRegisterLink={vi.fn()}
        onHandover={vi.fn()}
      />,
    );
    expect(screen.getByText("代行入力あり")).toBeVisible();
    expect(container.outerHTML).not.toContain(secretProxyUserId);
  });

  it.each([false, true])("画面幅に応じて追加を抑止する（狭幅: %s）", async (narrow) => {
    const user = userEvent.setup();
    const changes = new EventTarget();
    vi.spyOn(window, "matchMedia").mockImplementation((media) => ({
      media,
      matches: narrow,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: changes.addEventListener.bind(changes),
      removeEventListener: changes.removeEventListener.bind(changes),
      dispatchEvent: changes.dispatchEvent.bind(changes),
    }));
    const { container } = renderComparisonHistory();
    await selectPatientByName(user);
    const add = await screen.findAllByRole("button", { name: "比較に追加" });
    const limit = narrow ? 2 : 3;
    for (const button of add.slice(0, limit)) await user.click(button);
    expect(add[limit]).toBeDisabled();
    expect(screen.getByText(/並列比較は最大3件/)).toBeVisible();
    const region = screen.getByRole("region", { name: "履歴の並列比較" });
    expect(within(region).getAllByText("記録元薬局")).toHaveLength(limit);
    expect(container.outerHTML).not.toContain("comparison-private");
    act(() => {
      changes.dispatchEvent(Object.assign(new Event("change"), { matches: true }));
    });
    expect(
      within(region)
        .getAllByText(/^比較本文/)
        .map((node) => node.textContent),
    ).toEqual(narrow ? ["比較本文1", "比較本文2"] : ["比較本文2", "比較本文3"]);
    expect(screen.queryAllByText(/直近に選択した2件/)).toHaveLength(narrow ? 0 : 1);
  });

  it("狭幅化で2件へ調整後に再拡大すると案内が消え3件目を再追加できる", async () => {
    const user = userEvent.setup();
    const changes = new EventTarget();
    vi.spyOn(window, "matchMedia").mockImplementation((media) => ({
      media,
      matches: false,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: changes.addEventListener.bind(changes),
      removeEventListener: changes.removeEventListener.bind(changes),
      dispatchEvent: changes.dispatchEvent.bind(changes),
    }));
    renderComparisonHistory();
    await selectPatientByName(user);
    const add = await screen.findAllByRole("button", { name: "比較に追加" });
    for (const button of add.slice(0, 3)) await user.click(button);
    act(() => {
      changes.dispatchEvent(Object.assign(new Event("change"), { matches: true }));
    });
    expect(screen.getByText(/直近に選択した2件/)).toBeVisible();
    act(() => {
      changes.dispatchEvent(Object.assign(new Event("change"), { matches: false }));
    });
    expect(screen.queryByText(/直近に選択した2件/)).toBeNull();
    const reAdd = screen.getAllByRole("button", { name: "比較に追加" })[0] as HTMLElement;
    expect(reAdd).toBeEnabled();
    await user.click(reAdd);
    const region = screen.getByRole("region", { name: "履歴の並列比較" });
    expect(within(region).getAllByText(/^比較本文/)).toHaveLength(3);
  });

  it("末尾の選択イベントが再取得で除外された後の狭幅化で有効な2件を維持し誤案内しない", async () => {
    const user = userEvent.setup();
    const changes = new EventTarget();
    vi.spyOn(window, "matchMedia").mockImplementation((media) => ({
      media,
      matches: false,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: changes.addEventListener.bind(changes),
      removeEventListener: changes.removeEventListener.bind(changes),
      dispatchEvent: changes.dispatchEvent.bind(changes),
    }));
    const events = Array.from({ length: 4 }, (_, index) =>
      baseEvent({
        id: `stale-resize-${index}`,
        event_type_name: `履歴${index + 1}`,
        draft: { SOAP: `本文${index + 1}` },
      }),
    );
    const baseProps = {
      selectionContextKey: "store-a:patient-1",
      canWrite: false,
      canConfirm: false,
      canLink: false,
      handoverStores: [],
      selectedEventId: null,
      revisions: [],
      links: [],
      isLoading: false,
      operationError: null,
      isWorking: false,
      onSelectEvent: vi.fn(),
      onRecordDraft: vi.fn(),
      onConfirm: vi.fn(),
      onCreateRevision: vi.fn(),
      onConfirmRevision: vi.fn(),
      onRecordNsipsChange: vi.fn(),
      onReconfirmNsips: vi.fn(),
      onRegisterLink: vi.fn(),
      onHandover: vi.fn(),
    };
    const { rerender } = render(<MedicationHistoryWorkspace {...baseProps} events={events} />);
    const add = screen.getAllByRole("button", { name: "比較に追加" });
    await user.click(add[0] as HTMLElement);
    await user.click(add[1] as HTMLElement);
    await user.click(add[2] as HTMLElement);

    rerender(
      <MedicationHistoryWorkspace
        {...baseProps}
        events={events.filter((_, index) => index !== 2)}
      />,
    );
    act(() => {
      changes.dispatchEvent(Object.assign(new Event("change"), { matches: true }));
    });
    const region = screen.getByRole("region", { name: "履歴の並列比較" });
    expect(
      within(region)
        .getAllByText(/^本文/)
        .map((node) => node.textContent),
    ).toEqual(["本文1", "本文2"]);
    expect(screen.queryByText(/直近に選択した2件/)).toBeNull();
  });

  it("頭書きの差分・変更なし・欠損・未確定を区別する", async () => {
    const user = userEvent.setup();
    renderComparisonHistory();
    await selectPatientByName(user);
    await user.click(await screen.findByRole("button", { name: /^比較記録1/ }));
    const diff = screen.getByRole("region", { name: "指導当時の頭書きとの差分" });
    expect(within(diff).getByText(/指導当時の取得日時:/)).toBeVisible();
    expect(within(diff).getByText("追加: 追加された項目")).toBeVisible();
    expect(within(diff).getByText("削除: 削除された項目")).toBeVisible();
    expect(within(diff).getByText("変更なし: 共通項目")).toBeVisible();
    expect(within(diff).getByText("追加: 発疹")).toBeVisible();
    expect(within(diff).getByText("削除: 眠気")).toBeVisible();
    expect(within(diff).getByText("追加: 追加併用薬")).toBeVisible();
    expect(within(diff).getByText("削除: 旧併用薬")).toBeVisible();
    expect(within(diff).getByText("削除: あり")).toBeVisible();
    await user.click(screen.getByRole("button", { name: /^比較記録2/ }));
    expect(within(diff).getByText(/指導当時の取得日時:/)).toBeVisible();
    expect(within(diff).getByText("指導当時から現在まで頭書きに変更はありません。")).toBeVisible();
    await user.click(screen.getByRole("button", { name: /^比較記録3/ }));
    expect(within(diff).getByText(/スナップショットが保存されていないため/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: /^比較記録4/ }));
    expect(
      within(diff).getByText("確定時に指導当時の頭書きスナップショットが保存されます。"),
    ).toBeVisible();
  });

  it("確定済みの訂正・追記がある記録は有効記載を表示し原記載を履歴として参照できる", async () => {
    const user = userEvent.setup();
    const events = [
      baseEvent({
        id: "revised-event",
        event_type_name: "訂正あり記録",
        confirmed_at: "2026-01-01T11:00:00+09:00",
        draft: { SOAP: "訂正前の原記載" },
        effective_entries: { SOAP: "訂正後の有効記載\n確定済み追記" },
        has_confirmed_revisions: true,
      }),
      baseEvent({
        id: "plain-event",
        event_type_name: "通常確定記録",
        confirmed_at: "2026-01-02T11:00:00+09:00",
        draft: { SOAP: "通常の確定本文" },
        effective_entries: { SOAP: "通常の確定本文" },
        has_confirmed_revisions: false,
      }),
    ];
    render(
      <MedicationHistoryWorkspace
        selectionContextKey="store-a:patient-1"
        canWrite={false}
        canConfirm={false}
        canLink={false}
        handoverStores={[]}
        events={events}
        selectedEventId={null}
        revisions={[]}
        links={[]}
        isLoading={false}
        operationError={null}
        isWorking={false}
        onSelectEvent={vi.fn()}
        onRecordDraft={vi.fn()}
        onConfirm={vi.fn()}
        onCreateRevision={vi.fn()}
        onConfirmRevision={vi.fn()}
        onRecordNsipsChange={vi.fn()}
        onReconfirmNsips={vi.fn()}
        onRegisterLink={vi.fn()}
        onHandover={vi.fn()}
      />,
    );
    const addButtons = screen.getAllByRole("button", { name: "比較に追加" });
    await user.click(addButtons[0] as HTMLElement);
    await user.click(addButtons[1] as HTMLElement);

    const comparison = screen.getByRole("region", { name: "履歴の並列比較" });
    const [revisedCard, plainCard] = within(comparison).getAllByRole("article");
    const revised = revisedCard as HTMLElement;
    const plain = plainCard as HTMLElement;
    expect(within(revised).getByText(/確定済み（追記・訂正反映済み）/)).toBeVisible();
    expect(within(revised).getByText(/訂正後の有効記載/)).toBeVisible();
    expect(within(revised).getByText(/確定済み追記/)).toBeVisible();
    const summary = within(revised).getByText("原記載（履歴）");
    expect(summary).toBeVisible();
    await user.click(summary);
    expect(within(revised).getByText("訂正前の原記載")).toBeVisible();

    expect(within(plain).queryByText("原記載（履歴）")).toBeNull();
    expect(within(plain).queryByText(/追記・訂正反映済み/)).toBeNull();
    expect(within(plain).getByText("通常の確定本文")).toBeVisible();
  });
});
