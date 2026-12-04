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
