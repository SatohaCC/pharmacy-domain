import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { CreateRetentionExportInput } from "./api";
import { RetentionExportWorkspace } from "./RetentionExportWorkspace";
import type { RetentionExportItem } from "./schemas";

function baseExport(overrides: Partial<RetentionExportItem> = {}): RetentionExportItem {
  return {
    id: "retention-1",
    corporation_id: "corp-1",
    store_ids: ["store-1"],
    record_types: ["medication_history", "prescription"],
    retention_until: "2031-03-31",
    custodian_name: "保管担当者",
    status: "approved",
    storage_contract_confirmed: true,
    record_counts: [],
    approved_by: "vendor-1",
    approved_at: "2031-01-10T00:00:00Z",
    exported_at: null,
    idempotency_key: null,
    handed_over_at: null,
    received_by: null,
    received_at: null,
    restore_verified_by: null,
    restore_verified_at: null,
    evidence: "廃業届出の控え",
    recorded_by: "vendor-1",
    ...overrides,
  };
}

const preparingExport = baseExport({ id: "retention-preparing", status: "preparing" });
const approvedExport = baseExport({ id: "retention-1" });
const exportedExport = baseExport({ id: "retention-exported", status: "exported" });

function renderWorkspace(overrides: Partial<Parameters<typeof RetentionExportWorkspace>[0]> = {}) {
  const handlers = {
    onCreate: vi.fn<(input: CreateRetentionExportInput) => void>(),
    onApprove: vi.fn<(exportId: string) => void>(),
    onExport: vi.fn<(exportId: string, key: string, counts: Array<[string, number]>) => void>(),
    onHandOver: vi.fn<(exportId: string) => void>(),
    onReceive: vi.fn<(exportId: string) => void>(),
    onConfirmRestore: vi.fn<(exportId: string) => void>(),
  };
  render(
    <RetentionExportWorkspace
      exports={[preparingExport, approvedExport, exportedExport]}
      isLoading={false}
      operationError={null}
      isWorking={false}
      {...handlers}
      {...overrides}
    />,
  );
  return handlers;
}

describe("RetentionExportWorkspace", () => {
  it("承認・出力・引渡しの操作を呼び出す", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace();

    expect(screen.getByText("状態: preparing")).toBeVisible();
    expect(screen.getAllByText("保管期限: 2031-03-31")).toHaveLength(3);

    const [approveButton] = screen.getAllByRole("button", { name: "承認する" });
    if (!approveButton) throw new Error("承認するボタンがありません");
    await user.click(approveButton);
    expect(handlers.onApprove).not.toHaveBeenCalled();
    const onApproveDialog = await screen.findByRole("dialog", { name: "出力を承認" });
    await user.click(within(onApproveDialog).getByRole("button", { name: "キャンセル" }));
    expect(handlers.onApprove).not.toHaveBeenCalled();
    await user.click(approveButton);
    await user.click(
      within(await screen.findByRole("dialog", { name: "出力を承認" })).getByRole("button", {
        name: "確認して進む",
      }),
    );
    expect(handlers.onApprove).toHaveBeenCalledWith("retention-preparing");

    await user.type(screen.getByLabelText("retention-1の冪等キー"), "retention-key-1");
    await user.type(
      screen.getByLabelText("retention-1の出力件数"),
      "medication_history:12, prescription:7",
    );
    await user.click(screen.getByRole("button", { name: "出力する" }));
    expect(handlers.onExport).not.toHaveBeenCalled();
    const onExportDialog = await screen.findByRole("dialog", { name: "法定保存データを出力" });
    await user.click(within(onExportDialog).getByRole("button", { name: "キャンセル" }));
    expect(handlers.onExport).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "出力する" }));
    await user.click(
      within(await screen.findByRole("dialog", { name: "法定保存データを出力" })).getByRole(
        "button",
        { name: "確認して進む" },
      ),
    );
    expect(handlers.onExport).toHaveBeenCalledWith("retention-1", "retention-key-1", [
      ["medication_history", 12],
      ["prescription", 7],
    ]);

    await user.click(screen.getByRole("button", { name: "引き渡す" }));
    expect(handlers.onHandOver).not.toHaveBeenCalled();
    const onHandOverDialog = await screen.findByRole("dialog", { name: "出力データを引き渡す" });
    await user.click(within(onHandOverDialog).getByRole("button", { name: "キャンセル" }));
    expect(handlers.onHandOver).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "引き渡す" }));
    await user.click(
      within(await screen.findByRole("dialog", { name: "出力データを引き渡す" })).getByRole(
        "button",
        { name: "確認して進む" },
      ),
    );
    expect(handlers.onHandOver).toHaveBeenCalledWith("retention-exported");
  });

  it.each([
    "medication_history:",
    "medication_history:-1",
    "medication_history:1.5",
    "medication_history:1e3",
    "medication_history:1:2",
    "medication_history:9007199254740993",
  ])("件数が不正な出力件数「%s」はエラーになりAPIを呼ばない", async (raw) => {
    const user = userEvent.setup();
    const handlers = renderWorkspace();

    await user.type(screen.getByLabelText("retention-1の出力件数"), raw);
    await user.click(screen.getByRole("button", { name: "出力する" }));

    expect(screen.getByRole("alert")).toHaveTextContent(
      `出力件数は「記録種別:件数」の形式で指定してください: ${raw}`,
    );
    expect(handlers.onExport).not.toHaveBeenCalled();
  });

  it("作成時に法人・店舗・期限・保管担当者を渡す", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace({ exports: [] });

    await user.type(screen.getByLabelText("出力対象法人ID"), "corp-1");
    await user.type(screen.getByLabelText("対象店舗ID"), "store-1, store-2");
    await user.type(screen.getByLabelText("保管担当者名"), "保管担当者");
    await user.click(screen.getByLabelText("保管契約を確認済み"));
    await user.click(screen.getByRole("button", { name: "作成する" }));

    expect(handlers.onCreate).toHaveBeenCalledWith(
      expect.objectContaining({
        corporation_id: "corp-1",
        store_ids: ["store-1", "store-2"],
        retention_until: "2031-03-31",
        custodian_name: "保管担当者",
        storage_contract_confirmed: true,
      }),
    );
  });

  it("テナントでは表示中の店舗を選んで出力対象にできる", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace({
      exports: [],
      storeOptions: [
        { value: "store-1", label: "さくら本店" },
        { value: "store-2", label: "さくら支店" },
      ],
    });
    await user.type(screen.getByLabelText("出力対象法人ID"), "corp-1");
    await user.click(screen.getByRole("checkbox", { name: "さくら支店" }));
    await user.type(screen.getByLabelText("保管担当者名"), "保管担当者");
    await user.click(screen.getByLabelText("保管契約を確認済み"));
    await user.click(screen.getByRole("button", { name: "作成する" }));

    expect(handlers.onCreate).toHaveBeenCalledWith(
      expect.objectContaining({ corporation_id: "corp-1", store_ids: ["store-2"] }),
    );
  });

  it("受領と復元確認の操作を呼び出す", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace({
      exports: [
        baseExport({ id: "retention-handed-over", status: "handed_over" }),
        baseExport({ id: "retention-received", status: "received" }),
      ],
    });

    await user.click(screen.getByRole("button", { name: "受領する" }));
    expect(handlers.onReceive).not.toHaveBeenCalled();
    const onReceiveDialog = await screen.findByRole("dialog", { name: "出力データを受領" });
    await user.click(within(onReceiveDialog).getByRole("button", { name: "キャンセル" }));
    expect(handlers.onReceive).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "受領する" }));
    await user.click(
      within(await screen.findByRole("dialog", { name: "出力データを受領" })).getByRole("button", {
        name: "確認して進む",
      }),
    );
    expect(handlers.onReceive).toHaveBeenCalledWith("retention-handed-over");

    await user.click(screen.getByRole("button", { name: "復元確認する" }));
    expect(handlers.onConfirmRestore).not.toHaveBeenCalled();
    const onConfirmRestoreDialog = await screen.findByRole("dialog", {
      name: "出力データの復元を確認",
    });
    await user.click(within(onConfirmRestoreDialog).getByRole("button", { name: "キャンセル" }));
    expect(handlers.onConfirmRestore).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "復元確認する" }));
    await user.click(
      within(await screen.findByRole("dialog", { name: "出力データの復元を確認" })).getByRole(
        "button",
        { name: "確認して進む" },
      ),
    );
    expect(handlers.onConfirmRestore).toHaveBeenCalledWith("retention-received");
  });
});
