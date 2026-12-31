import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { StoreSettingsContainer } from "./StoreSettingsContainer";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("権限がなければ警告のみ表示し設定内容を見せない", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    Response.json(
      { code: "FORBIDDEN", detail: "指定された操作を行う権限がありません。" },
      { status: 403 },
    ),
  );
  render(
    <QueryProvider>
      <StoreSettingsContainer storeId="store-a" />
    </QueryProvider>,
  );
  expect(await screen.findByText(/店舗設定を変更する権限がありません/)).toBeVisible();
  expect(screen.queryByRole("tab", { name: "検査値設定" })).toBeNull();
  expect(screen.queryByRole("button", { name: "店舗設定を保存" })).toBeNull();
});

it("マスタ系タブで検査値を保存できる", async () => {
  const user = userEvent.setup();
  let local = {
    version: "v1",
    checklists: { prescription: ["SOAP"] },
    nsips_change_policy: null,
    masters: { lab_items: [], questionnaire_items: [], current_entry_fields: [] },
    footer_display: null,
  };
  const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.includes("managing-pharmacist")) {
      return Response.json({ candidates: [], history: [] });
    }
    if (init?.method?.toLowerCase() === "put" && typeof init.body === "string") {
      local = { ...JSON.parse(init.body), version: "v2" };
    }
    return Response.json({
      local,
      inherited: null,
      event_types: [{ id: "prescription", name: "処方箋受付", custom: false, active: true }],
    });
  });
  render(
    <QueryProvider>
      <StoreSettingsContainer storeId="store-a" />
    </QueryProvider>,
  );
  await user.click(await screen.findByRole("tab", { name: "検査値設定" }));
  const field = await screen.findByRole("textbox", { name: "検査値項目" });
  await user.type(field, "HbA1c,%,4.6,6.2");
  await user.click(screen.getByRole("button", { name: "店舗設定を保存" }));
  await waitFor(() => {
    expect(fetch).toHaveBeenCalledWith(
      "/api/tenant/medication-history/settings/stores/store-a/store-settings",
      expect.objectContaining({
        method: expect.stringMatching(/^put$/i),
        body: expect.stringContaining("HbA1c"),
      }),
    );
  });
  expect(await screen.findByText("店舗設定を保存しました。")).toBeVisible();
});

it("既存3項目フッター設定に過去処方マトリクス・使用薬剤履歴・検査値・処方監査・残薬確認を補完して表示切替と保存ができる", async () => {
  const user = userEvent.setup();
  const existingFooter = [
    { key: "inquiry", visible: true },
    { key: "timeline", visible: true },
    { key: "summary", visible: false },
  ];
  let local = {
    version: "v1",
    checklists: { prescription: ["SOAP"] },
    nsips_change_policy: null,
    masters: { lab_items: [], questionnaire_items: [], current_entry_fields: [] },
    footer_display: existingFooter,
  };
  let savedFooter: typeof existingFooter | { key: string; visible: boolean }[] | null = null;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.includes("managing-pharmacist")) {
      return Response.json({ candidates: [], history: [] });
    }
    if (init?.method?.toLowerCase() === "put" && typeof init.body === "string") {
      const body = JSON.parse(init.body) as typeof local;
      savedFooter = body.footer_display;
      local = { ...body, version: "v2" };
    }
    return Response.json({
      local,
      inherited: null,
      event_types: [{ id: "prescription", name: "処方箋受付", custom: false, active: true }],
    });
  });
  render(
    <QueryProvider>
      <StoreSettingsContainer storeId="store-a" />
    </QueryProvider>,
  );

  await user.click(await screen.findByRole("tab", { name: "画面表示設定" }));

  // 表示用の欠落キー補完だけでは保存対象にしない。
  const matrixSwitch = await screen.findByRole("switch", { name: "過去処方マトリクスを表示" });
  expect(matrixSwitch).toBeChecked();
  await user.click(screen.getByRole("button", { name: "店舗設定を保存" }));
  await waitFor(() => expect(savedFooter).toEqual(existingFooter));
  savedFooter = null;

  // 利用者が切替を操作した場合は補完された設定を保存する。
  await user.click(matrixSwitch);
  expect(matrixSwitch).not.toBeChecked();

  const usageSwitch = await screen.findByRole("switch", { name: "使用薬剤履歴を表示" });
  expect(usageSwitch).toBeChecked();
  const labSwitch = await screen.findByRole("switch", { name: "検査値を表示" });
  expect(labSwitch).toBeChecked();
  const auditSwitch = await screen.findByRole("switch", { name: "処方監査を表示" });
  expect(auditSwitch).toBeChecked();

  await user.click(screen.getByRole("button", { name: "店舗設定を保存" }));
  await waitFor(() => {
    expect(savedFooter).toEqual([
      { key: "inquiry", visible: true },
      { key: "timeline", visible: true },
      { key: "summary", visible: false },
      { key: "prescription_matrix", visible: false },
      { key: "medication_usage_history", visible: true },
      { key: "lab_result", visible: true },
      { key: "prescription_audit", visible: true },
      { key: "remaining_medication", visible: true },
    ]);
  });
  expect(await screen.findByText("店舗設定を保存しました。")).toBeVisible();
});
