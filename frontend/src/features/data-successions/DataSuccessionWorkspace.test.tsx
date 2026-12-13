import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { InitiateSuccessionInput } from "./api";
import { DataSuccessionWorkspace } from "./DataSuccessionWorkspace";
import type { SuccessionItem } from "./schemas";

function baseSuccession(overrides: Partial<SuccessionItem> = {}): SuccessionItem {
  return {
    id: "succession-1",
    kind: "business_transfer",
    source_corporation_id: "source-corp",
    target_corporation_id: "target-corp",
    migration_date: "2026-04-01",
    store_id_continuity: "continue_existing",
    store_ids: ["store-1"],
    record_types: ["dispensing", "billing"],
    consent_policy: "patient_consent",
    status: "approved",
    approved_by: "vendor-1",
    approved_at: "2026-03-01T00:00:00Z",
    executed_at: null,
    idempotency_key: null,
    copied_store_ids: [],
    pending_store_ids: ["store-1"],
    id_mapping: [],
    evidence: "譲渡契約書",
    recorded_by: "vendor-1",
    ...overrides,
  };
}

const draftSuccession = baseSuccession({
  id: "succession-draft",
  status: "draft",
  approved_by: null,
  approved_at: null,
});
const approvedSuccession = baseSuccession({ id: "succession-1" });

function renderWorkspace(overrides: Partial<Parameters<typeof DataSuccessionWorkspace>[0]> = {}) {
  const handlers = {
    onInitiate: vi.fn<(input: InitiateSuccessionInput) => void>(),
    onApprove: vi.fn<(successionId: string) => void>(),
    onExecute: vi.fn<(successionId: string, idempotencyKey: string) => void>(),
    onRecordCopy: vi.fn<(successionId: string, source: string, target: string) => void>(),
    onCheckRetroactive:
      vi.fn<(successionId: string, recordDate: string, confirmed: boolean) => void>(),
  };
  render(
    <DataSuccessionWorkspace
      successions={[draftSuccession, approvedSuccession]}
      isLoading={false}
      operationError={null}
      retroactiveAllowed={null}
      retroactiveError={null}
      retroactiveSuccession={null}
      isWorking={false}
      {...handlers}
      {...overrides}
    />,
  );
  return handlers;
}

describe("DataSuccessionWorkspace", () => {
  it("対象・件数確認から承認・実行・照合の操作を呼び出す", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace();

    expect(screen.getAllByText("未コピー店舗: store-1")).toHaveLength(2);

    await user.click(screen.getByRole("button", { name: "承認する" }));
    expect(handlers.onApprove).toHaveBeenCalledWith("succession-draft");

    await user.type(screen.getByLabelText("succession-1の冪等キー"), "succession-key-1");
    await user.click(screen.getByRole("button", { name: "実行する" }));
    expect(handlers.onExecute).toHaveBeenCalledWith("succession-1", "succession-key-1");
  });

  it("遡及修正の拒否と参照範囲を表示する", async () => {
    const user = userEvent.setup();
    renderWorkspace({
      retroactiveAllowed: null,
      retroactiveError: "譲渡前の確定済み実績は変更できません。",
      retroactiveSuccession: baseSuccession({ id: "succession-1", status: "executed" }),
    });

    expect(screen.getByRole("alert")).toHaveTextContent("譲渡前の確定済み実績は変更できません。");
    expect(screen.getByText("承認済み参照範囲の移行日: 2026-04-01")).toBeVisible();
    expect(screen.getByText("承認済み参照範囲の店舗: store-1")).toBeVisible();

    await user.type(screen.getByLabelText("照会対象の承継ID"), "succession-1");
    await user.click(screen.getByRole("button", { name: "遡及可否を照会する" }));
  });

  it("下書き作成時に対象店舗と移行日を渡す", async () => {
    const user = userEvent.setup();
    const handlers = renderWorkspace({ successions: [] });

    await user.type(screen.getByLabelText("承継元法人ID"), "source-corp");
    await user.type(screen.getByLabelText("承継先法人ID"), "target-corp");
    await user.type(screen.getByLabelText("対象店舗ID"), "store-1, store-2");
    await user.click(screen.getByRole("button", { name: "下書きを作成する" }));

    expect(handlers.onInitiate).toHaveBeenCalledWith(
      expect.objectContaining({
        source_corporation_id: "source-corp",
        target_corporation_id: "target-corp",
        migration_date: "2026-04-01",
        store_ids: ["store-1", "store-2"],
      }),
    );
  });
});
