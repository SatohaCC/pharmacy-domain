import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { MedicationHistoryContainer } from "./MedicationHistoryContainer";
import { MedicationHistoryWorkspace } from "./MedicationHistoryWorkspace";
import type { CareEvent, CareEventLink, MedicationRevision } from "./schemas";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
    push: vi.fn(),
  }),
  usePathname: () => "/tenant/medication-history",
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

describe("MedicationHistoryWorkspace", () => {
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

    await user.type(screen.getByRole("textbox", { name: "引継ぎ先店舗ID" }), "store-b");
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
    await user.selectOptions(
      screen.getByRole("combobox", { name: "追記・訂正の種別" }),
      "addendum",
    );
    await user.type(screen.getByRole("textbox", { name: "追記・訂正の内容" }), "追記テスト");
    await user.type(screen.getByRole("textbox", { name: "追記・訂正の理由" }), "理由テスト");
    await user.type(screen.getByRole("textbox", { name: "確認するNSIPS受信版" }), "abc");
    await user.click(screen.getByRole("button", { name: "NSIPS変更を反映" }));
    expect(screen.getByRole("alert")).toBeVisible();
    await user.type(screen.getByRole("textbox", { name: "関連先イベントID" }), "event-99");
    await user.type(screen.getByRole("textbox", { name: "引継ぎ先店舗ID" }), "store-z");

    // 別イベントへ切り替えると全入力欄・種別・バリデーションエラーが初期化される。
    rerender(<MedicationHistoryWorkspace {...baseProps} selectedEventId="event-2" />);
    expect(screen.getByRole("textbox", { name: "記載内容" })).toHaveValue("");
    expect(screen.getByRole("combobox", { name: "追記・訂正の種別" })).toHaveValue("correction");
    expect(screen.getByRole("textbox", { name: "追記・訂正の内容" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "追記・訂正の理由" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "確認するNSIPS受信版" })).toHaveValue("");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("textbox", { name: "関連先イベントID" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "引継ぎ先店舗ID" })).toHaveValue("");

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
      const alert = screen.getByRole("alert");
      expect(alert).toHaveTextContent("確認するNSIPS受信版は1以上の整数で入力してください。");
      expect(versionInput).toHaveAttribute("aria-invalid", "true");
      expect(versionInput).toHaveAttribute("aria-describedby", alert.id);
    }
    expect(handlers.onRecordNsipsChange).not.toHaveBeenCalled();
    expect(handlers.onReconfirmNsips).not.toHaveBeenCalled();
  });
});

describe("MedicationHistoryContainer", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("AC-02: mutation 失敗後に別 mutation を実行・成功させると古いエラー表示が消える", async () => {
    const user = userEvent.setup();
    let confirmCompleted = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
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

    await user.type(await screen.findByRole("textbox", { name: "店舗ID" }), "store-a");
    await user.type(screen.getByRole("textbox", { name: "患者ID" }), "patient-1");
    await user.click(screen.getByRole("button", { name: "薬歴を検索" }));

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

  it("mutation 実行中は検索ボタンとイベント選択ボタンが無効化される", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = (
        init?.method ?? (input instanceof Request ? input.method : "GET")
      ).toUpperCase();
      if (url.endsWith("/api/auth/me")) {
        return Response.json(tenantAuthUser);
      }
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

    await user.type(await screen.findByRole("textbox", { name: "店舗ID" }), "store-a");
    await user.type(screen.getByRole("textbox", { name: "患者ID" }), "patient-1");
    await user.click(screen.getByRole("button", { name: "薬歴を検索" }));

    const eventButtons = await screen.findAllByRole("button", { name: /処方箋受付/ });
    await user.click(eventButtons[0] as HTMLElement);
    await user.click(screen.getByRole("button", { name: "下書きを保存" }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "薬歴を検索" })).toBeDisabled();
      expect(eventButtons[1]).toBeDisabled();
    });
  });
});
