import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FacilityStandardsWorkspace } from "./FacilityStandardsWorkspace";
import type { ComplianceAssessment, ExternalSummary, FacilityNotification } from "./schemas";

const summaries: ExternalSummary[] = [
  {
    id: "eps-1",
    store_id: "store-1",
    target_period_start: "2025-05-01",
    target_period_end: "2026-04-30",
    source_note: "譲受元薬局の月次実績報告",
    confirmed_at: "2026-04-01T00:00:00Z",
    summary_values: [["rx_count", "1200"]],
  },
];

const assessments: ComplianceAssessment[] = [
  {
    id: "assess-1",
    store_id: "store-1",
    requirement_version_id: "req-r8-001",
    result: "indeterminate",
    assessed_at: "2026-04-02T00:00:00Z",
    assessed_by: "manager-1",
    reasons: ["外部実績の根拠が未確認"],
    evidence_refs: [],
    external_summary_id: null,
    group_assessment_id: null,
    verified_evidence_ids: [],
    effective_for_billing: false,
  },
];

const notifications: FacilityNotification[] = [
  {
    id: "notif-1",
    kind: "new",
    status: "submitted",
    store_id: "store-1",
    requirement_version_id: "req-r8-001",
    assessment_id: "assess-1",
    evidence_refs: ["ledger-2026-04"],
    applicable_from: "2026-05-01",
    applicable_to: null,
    submitted_at: "2026-04-10T00:00:00Z",
    confirmed_at: null,
    withdrawn_at: null,
    history: ["submitted"],
    effective_for_billing: false,
  },
];

const storeOptions = [{ value: "store-1", label: "さくら本店" }];

describe("FacilityStandardsWorkspace", () => {
  it("根拠不足の判定不能と届出の受理確認を表示する", async () => {
    const user = userEvent.setup();
    const onRegisterSummary = vi.fn();
    const onAssess = vi.fn();
    const onDraft = vi.fn();
    const onTransition = vi.fn();
    const onStoreIdChange = vi.fn();
    render(
      <FacilityStandardsWorkspace
        storeId="store-1"
        storeOptions={storeOptions}
        summaries={summaries}
        assessments={assessments}
        notifications={notifications}
        actionError={null}
        isWorking={false}
        onStoreIdChange={onStoreIdChange}
        onRegisterSummary={onRegisterSummary}
        onAssess={onAssess}
        onDraft={onDraft}
        onTransition={onTransition}
      />,
    );

    expect(screen.getByText(/判定: indeterminate（判定不能）/)).toBeInTheDocument();
    expect(screen.getByText(/届出の下書きを作成する/)).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "店舗ID" })).not.toBeInTheDocument();

    await user.clear(screen.getByRole("textbox", { name: "確認済み実績ID" }));
    await user.type(screen.getByRole("textbox", { name: "確認済み実績ID" }), "missing-evidence-1");
    await user.click(screen.getByRole("button", { name: "評価を実行する" }));
    expect(onAssess).toHaveBeenCalledWith(
      expect.objectContaining({
        store_id: "store-1",
        requirement_version_id: "req-r8-001",
        verified_evidence_ids: ["missing-evidence-1"],
      }),
    );

    await user.click(screen.getByRole("button", { name: "受理を確認する" }));
    expect(onTransition).toHaveBeenCalledWith("notif-1", "confirm");
  });

  it("外部実績サマリーの登録操作を渡し、店舗未選択時は送信を抑止する", async () => {
    const user = userEvent.setup();
    const onRegisterSummary = vi.fn();
    const view = render(
      <FacilityStandardsWorkspace
        storeId=""
        storeOptions={storeOptions}
        summaries={[]}
        assessments={[]}
        notifications={[]}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onRegisterSummary={onRegisterSummary}
        onAssess={vi.fn()}
        onDraft={vi.fn()}
        onTransition={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "サマリーを登録する" }));
    expect(onRegisterSummary).not.toHaveBeenCalled();
    expect(screen.getByText("対象店舗を選択してください。")).toBeVisible();

    view.rerender(
      <FacilityStandardsWorkspace
        storeId="store-1"
        storeOptions={storeOptions}
        summaries={[]}
        assessments={[]}
        notifications={[]}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onRegisterSummary={onRegisterSummary}
        onAssess={vi.fn()}
        onDraft={vi.fn()}
        onTransition={vi.fn()}
      />,
    );
    await user.clear(screen.getByRole("textbox", { name: "出典メモ" }));
    await user.type(screen.getByRole("textbox", { name: "出典メモ" }), "譲受元薬局の月次実績報告");
    await user.click(screen.getByRole("button", { name: "サマリーを登録する" }));
    expect(onRegisterSummary).toHaveBeenCalledWith(
      expect.objectContaining({
        store_id: "store-1",
        source_note: "譲受元薬局の月次実績報告",
      }),
    );
  });

  it("参照専用モードでは書込操作を表示せず、詳細表示を通知する", async () => {
    const user = userEvent.setup();
    const onSelectNotification = vi.fn();
    render(
      <FacilityStandardsWorkspace
        storeId="store-1"
        summaries={summaries}
        assessments={assessments}
        notifications={notifications}
        actionError={null}
        isWorking={false}
        readOnly
        selectedNotification={notifications[0]}
        onSelectNotification={onSelectNotification}
        onStoreIdChange={vi.fn()}
      />,
    );

    expect(screen.getByText(/判定: indeterminate（判定不能）/)).toBeInTheDocument();
    expect(screen.queryByText("外部実績サマリーの登録")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "サマリーを登録する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "評価を実行する" })).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "届出の下書きを作成する" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "提出する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "受理を確認する" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("行政届出の詳細")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "詳細を表示する" }));
    expect(onSelectNotification).toHaveBeenCalledWith("notif-1");
  });

  it("法人一般者向け閲覧専用モードではサマリー一覧を表示し閲覧専用案内を出す", () => {
    render(
      <FacilityStandardsWorkspace
        storeId="store-1"
        storeOptions={storeOptions}
        showExternalSummaries
        viewerNotice="閲覧専用です。"
        summaries={summaries}
        assessments={assessments}
        notifications={notifications}
        actionError={null}
        isWorking={false}
        readOnly
        onSelectNotification={vi.fn()}
        onStoreIdChange={vi.fn()}
      />,
    );

    expect(screen.getByText("閲覧専用モード")).toBeVisible();
    expect(screen.getByText("閲覧専用です。")).toBeVisible();
    expect(screen.getByText(/譲受元薬局の月次実績報告/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "サマリーを登録する" })).not.toBeInTheDocument();
  });
});
