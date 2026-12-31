import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { CarePersonalSettingsPanel } from "./CarePersonalSettingsPanel";
import { CareSettingsPanel } from "./CareSettingsPanel";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("店舗の版と上書き項目を店舗の設定 API に保存する", async () => {
  const user = userEvent.setup();
  let local = {
    version: "initial-version",
    checklists: { prescription: ["店舗の確認項目"] },
    nsips_change_policy: null,
  };
  const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
    if (init?.method?.toLowerCase() === "put" && typeof init.body === "string") {
      local = { ...JSON.parse(init.body), version: "next-version" };
    }
    return Response.json({
      local,
      inherited: { version: "corp-version", checklists: {}, nsips_change_policy: "keep_completed" },
      event_types: [{ id: "prescription", name: "処方箋受付", custom: false, active: true }],
    });
  });

  render(
    <QueryProvider>
      <CareSettingsPanel storeId="store-a" />
    </QueryProvider>,
  );

  await user.click(screen.getByText("店舗の薬歴設定"));
  const checklist = await screen.findByRole("textbox", { name: "チェック項目" });
  await user.clear(checklist);
  await user.type(checklist, "新しい確認項目");
  await user.click(screen.getByRole("button", { name: "薬歴設定を保存" }));

  await waitFor(() => {
    expect(fetch).toHaveBeenCalledWith(
      "/api/tenant/medication-history/settings/stores/store-a",
      expect.objectContaining({
        method: expect.stringMatching(/^put$/i),
        body: JSON.stringify({
          version: "initial-version",
          checklists: { prescription: ["新しい確認項目"] },
          nsips_change_policy: null,
        }),
      }),
    );
  });
  expect(await screen.findByText("薬歴設定を保存しました。")).toBeVisible();
  expect(screen.queryByRole("heading", { name: "法人独自のイベント種別" })).toBeNull();
});

it("個人設定への拒否を表示し、保存操作を出さない", async () => {
  const user = userEvent.setup();
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    Response.json(
      { code: "FORBIDDEN", detail: "指定された操作を行う権限がありません。" },
      { status: 403 },
    ),
  );

  render(
    <QueryProvider>
      <CarePersonalSettingsPanel />
    </QueryProvider>,
  );

  await user.click(screen.getByText("薬歴の個人設定"));

  expect(await screen.findByRole("alert")).toBeVisible();
  expect(screen.queryByRole("button", { name: "個人設定を保存" })).toBeNull();
});

it("再取得で保存済み設定の版が変わっても入力を保ち、古い版で保存しない", async () => {
  const user = userEvent.setup();
  let version = "before";
  let item = "サーバーの初期項目";
  const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
    Response.json({
      local: { version, checklists: { prescription: [item] }, nsips_change_policy: null },
      inherited: null,
      event_types: [{ id: "prescription", name: "処方箋受付", custom: false, active: true }],
    }),
  );
  render(
    <QueryProvider>
      <CareSettingsPanel storeId={null} />
    </QueryProvider>,
  );

  await user.click(screen.getByText("法人の薬歴設定"));
  const checklist = await screen.findByRole("textbox", { name: "チェック項目" });
  await user.clear(checklist);
  await user.type(checklist, "保存前の入力");

  version = "after";
  item = "他の管理者が保存した項目";
  fireEvent(window, new Event("visibilitychange"));

  expect(await screen.findByRole("alert")).toHaveTextContent("設定が更新されています");
  expect(checklist).toHaveValue("保存前の入力");
  const save = screen.getByRole("button", { name: "薬歴設定を保存" });
  expect(save).toBeDisabled();
  expect(fetch.mock.calls.every(([, options]) => options?.method?.toLowerCase() === "get")).toBe(
    true,
  );

  await user.click(screen.getByRole("button", { name: "編集を破棄して再読込" }));
  await waitFor(() => expect(checklist).toHaveValue("他の管理者が保存した項目"));
});

it("既存3項目の個人フッター設定に過去処方マトリクス・使用薬剤履歴・検査値・処方監査・残薬確認を補完して保存できる", async () => {
  const user = userEvent.setup();
  let footerDisplay: { key: string; visible: boolean }[] = [
    { key: "timeline", visible: true },
    { key: "summary", visible: true },
    { key: "inquiry", visible: false },
  ];
  let savedBody: { footer_display: { key: string; visible: boolean }[] | null } | null = null;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.includes("/settings/personal/footer")) {
      const body = JSON.parse(String(init?.body)) as typeof savedBody;
      savedBody = body;
      if (body?.footer_display) footerDisplay = body.footer_display;
      return Response.json({ history_order: "newest_first", footer_display: footerDisplay });
    }
    return Response.json({ history_order: "newest_first", footer_display: footerDisplay });
  });

  render(
    <QueryProvider>
      <CarePersonalSettingsPanel />
    </QueryProvider>,
  );

  await user.click(screen.getByText("薬歴の個人設定"));

  // 既存3項目の設定でも欠落キーが表示ONで補完される。
  const matrixSwitch = await screen.findByRole("switch", { name: "過去処方マトリクスを表示" });
  expect(matrixSwitch).toBeChecked();
  const usageSwitch = await screen.findByRole("switch", { name: "使用薬剤履歴を表示" });
  expect(usageSwitch).toBeChecked();
  const labSwitch = await screen.findByRole("switch", { name: "検査値を表示" });
  expect(labSwitch).toBeChecked();
  const auditSwitch = await screen.findByRole("switch", { name: "処方監査を表示" });
  expect(auditSwitch).toBeChecked();

  await user.click(screen.getByRole("button", { name: "フッター個人設定を保存" }));
  await waitFor(() => {
    expect(savedBody).toEqual({
      footer_display: [
        { key: "timeline", visible: true },
        { key: "summary", visible: true },
        { key: "inquiry", visible: false },
        { key: "prescription_matrix", visible: true },
        { key: "medication_usage_history", visible: true },
        { key: "lab_result", visible: true },
        { key: "prescription_audit", visible: true },
        { key: "remaining_medication", visible: true },
      ],
    });
  });
  expect(await screen.findByText("フッター個人設定を保存しました。")).toBeVisible();
});
