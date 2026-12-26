import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PeriodicReportsWorkspace } from "./PeriodicReportsWorkspace";
import type { MedicalSafetyInspection, PeriodicReport } from "./schemas";

const reports: PeriodicReport[] = [
  {
    id: "report-1",
    kind: "g_mis",
    status: "submitted",
    store_id: "store-1",
    target_period_start: "2025-04-01",
    target_period_end: "2026-03-31",
    submission_deadline: "2026-05-31",
    recipient: "地方厚生局",
    submission_copy_refs: ["gmis-copy-2026-05"],
    submitted_at: "2026-05-01T00:00:00Z",
    accepted_at: null,
    returned_at: null,
    return_reason: null,
    history: ["submitted"],
    is_accepted: false,
  },
];

const inspections: MedicalSafetyInspection[] = [
  {
    id: "inspection-1",
    store_id: "store-1",
    target_period_start: "2026-04-01",
    target_period_end: "2026-06-30",
    inspected_at: "2026-07-01T00:00:00Z",
    inspected_by: "manager-1",
    guideline_ref: "医療安全管理指針2026",
    procedure_refs: ["手順書-01"],
    findings: ["手順書の周知不足"],
    items: [
      {
        item_code: "safety-01",
        item_name: "インシデント報告手順",
        result: "compliant",
        note: null,
      },
    ],
    has_non_compliance: false,
  },
];

const storeOptions = [{ value: "store-1", label: "さくら本店" }];

describe("PeriodicReportsWorkspace", () => {
  it("提出控えつき報告の状態と受理・差戻し操作を表示し、点検記録を渡す", async () => {
    const user = userEvent.setup();
    const onDraft = vi.fn();
    const onTransition = vi.fn();
    const onRecordInspection = vi.fn();
    render(
      <PeriodicReportsWorkspace
        storeId="store-1"
        storeOptions={storeOptions}
        reports={reports}
        inspections={inspections}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onDraft={onDraft}
        onTransition={onTransition}
        onRecordInspection={onRecordInspection}
      />,
    );

    expect(screen.getByText(/種別: g_mis 状態: submitted/)).toBeInTheDocument();
    expect(screen.getByText(/提出控え: gmis-copy-2026-05/)).toBeInTheDocument();
    expect(screen.getByText(/点検: 医療安全管理指針2026/)).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "店舗ID" })).not.toBeInTheDocument();

    await user.clear(screen.getByRole("textbox", { name: "提出控え参照" }));
    await user.type(screen.getByRole("textbox", { name: "提出控え参照" }), "copy-next-1");
    await user.click(screen.getByRole("button", { name: "提出する" }));
    expect(onTransition).toHaveBeenCalledWith(
      "report-1",
      "submit",
      expect.objectContaining({ submission_copy_refs: ["copy-next-1"] }),
    );

    await user.click(screen.getByRole("button", { name: "受理を確認する" }));
    expect(onTransition).toHaveBeenCalledWith("report-1", "accept");

    await user.clear(screen.getByRole("textbox", { name: "医療安全管理指針" }));
    await user.type(
      screen.getByRole("textbox", { name: "医療安全管理指針" }),
      "医療安全管理指針2026",
    );
    await user.click(screen.getByRole("button", { name: "点検結果を記録する" }));
    expect(onRecordInspection).toHaveBeenCalledWith(
      expect.objectContaining({
        store_id: "store-1",
        guideline_ref: "医療安全管理指針2026",
      }),
    );
  });

  it("報告種別を Select で選び下書き作成操作を渡す（店舗未選択時は抑止する）", async () => {
    const user = userEvent.setup();
    const onDraft = vi.fn();
    const view = render(
      <PeriodicReportsWorkspace
        storeId=""
        storeOptions={storeOptions}
        reports={[]}
        inspections={[]}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onDraft={onDraft}
        onTransition={vi.fn()}
        onRecordInspection={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "報告の下書きを作成する" }));
    expect(onDraft).not.toHaveBeenCalled();
    expect(screen.getByText("対象店舗を選択してください。")).toBeVisible();

    view.rerender(
      <PeriodicReportsWorkspace
        storeId="store-1"
        storeOptions={storeOptions}
        reports={[]}
        inspections={[]}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onDraft={onDraft}
        onTransition={vi.fn()}
        onRecordInspection={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("combobox", { name: "報告種別" }));
    await user.click(await screen.findByRole("option", { name: "麻薬年間届" }));
    await user.click(screen.getByRole("button", { name: "報告の下書きを作成する" }));
    expect(onDraft).toHaveBeenCalledWith(
      expect.objectContaining({ store_id: "store-1", kind: "narcotics_annual" }),
    );
  });

  it("参照専用モードでは書込操作を表示せず、詳細表示を通知する", async () => {
    const user = userEvent.setup();
    const onSelectReport = vi.fn();
    render(
      <PeriodicReportsWorkspace
        storeId="store-1"
        reports={reports}
        inspections={inspections}
        actionError={null}
        isWorking={false}
        readOnly
        viewerNotice="閲覧専用です。"
        selectedReport={reports[0]}
        onSelectReport={onSelectReport}
        onStoreIdChange={vi.fn()}
      />,
    );

    expect(screen.getByText("閲覧専用モード")).toBeVisible();
    expect(screen.getByText(/種別: g_mis 状態: submitted/)).toBeInTheDocument();
    expect(screen.getByText(/点検: 医療安全管理指針2026/)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "報告の下書きを作成する" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "提出する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "受理を確認する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "差戻す" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "点検結果を記録する" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("定期行政報告の詳細")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(onSelectReport).toHaveBeenCalledWith("report-1");
  });
});
