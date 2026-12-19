import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import {
  ReimbursementMasterRolloutsWorkspace,
  rolloutHeading,
} from "./ReimbursementMasterRolloutsWorkspace";
import type { ReimbursementMasterRollout } from "./schemas";

const rollouts: [ReimbursementMasterRollout, ReimbursementMasterRollout] = [
  {
    id: "rollout-tokyo",
    kind: "drug_price",
    version: "2026-04",
    region: "東京都",
    effective_date: "2026-04-01",
    source_reference: "薬価基準収載資料",
    recorded_at: "2026-03-01T00:00:00Z",
    recorded_by: "vendor-1",
    evidence: null,
    store_applications: [
      {
        id: "application-a",
        rollout_id: "rollout-tokyo",
        store_id: "store-a",
        corporation_id: "corp-a",
        status: "applied",
        failure_reason: null,
        applied_at: "2026-04-01T09:00:00+09:00",
        recorded_at: "2026-04-01T00:00:00Z",
        recorded_by: "vendor-1",
      },
      {
        id: "application-b",
        rollout_id: "rollout-tokyo",
        store_id: "store-b",
        corporation_id: "corp-a",
        status: "failed",
        failure_reason: "端末がオフラインでした",
        applied_at: null,
        recorded_at: "2026-04-01T00:01:00Z",
        recorded_by: "vendor-1",
      },
      {
        id: "application-c",
        rollout_id: "rollout-tokyo",
        store_id: "store-c",
        corporation_id: "corp-a",
        status: "pending",
        failure_reason: null,
        applied_at: null,
        recorded_at: "2026-03-01T00:00:00Z",
        recorded_by: "vendor-1",
      },
    ],
  },
  {
    id: "rollout-osaka",
    kind: "dispensing_fee",
    version: "2026-10",
    region: "大阪府",
    effective_date: "2026-10-01",
    source_reference: null,
    recorded_at: "2026-09-01T00:00:00Z",
    recorded_by: "vendor-1",
    evidence: null,
    store_applications: [],
  },
];

function renderWorkspace(
  overrides: Partial<Parameters<typeof ReimbursementMasterRolloutsWorkspace>[0]> = {},
) {
  const props = {
    rollouts,
    actionError: null,
    isWorking: false,
    onRegister: vi.fn(),
    onApplied: vi.fn(),
    onFailed: vi.fn(),
    onRetry: vi.fn(),
    ...overrides,
  };
  render(<ReimbursementMasterRolloutsWorkspace {...props} />);
  return props;
}

// 対応ユースケース: docs/pharmacy/01-organization/use-cases/01-corporation/roll-out-reimbursement-master-data.md
describe("ReimbursementMasterRolloutsWorkspace", () => {
  it("AC-01: 地域と適用日の異なる版と店舗別の適用状態・失敗理由を表示する", () => {
    // Assert: 見出しで種別・地域・版・適用日を識別できる。
    expect(rolloutHeading(rollouts[0])).toBe("薬価 東京都 版 2026-04 適用日: 2026-04-01");
    expect(rolloutHeading(rollouts[1])).toBe("調剤報酬 大阪府 版 2026-10 適用日: 2026-10-01");

    renderWorkspace();

    expect(screen.getByText(/薬価 東京都 版 2026-04 適用日: 2026-04-01/)).toBeInTheDocument();
    expect(screen.getByText(/調剤報酬 大阪府 版 2026-10 適用日: 2026-10-01/)).toBeInTheDocument();
    expect(screen.getByText(/店舗ID: store-a 状態: 適用済み/)).toBeInTheDocument();
    expect(screen.getByText(/店舗ID: store-b 状態: 配信失敗/)).toBeInTheDocument();
    expect(screen.getByText(/失敗理由: 端末がオフラインでした/)).toBeInTheDocument();
    expect(screen.getByText(/店舗ID: store-c 状態: 適用予定/)).toBeInTheDocument();
  });

  it("配信登録を種別・地域・適用日・店舗指定で通知する", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Act
    await user.type(screen.getByRole("textbox", { name: "対象店舗ID" }), "store-a\nstore-b");
    await user.click(screen.getByRole("button", { name: "算定用マスタを配信する" }));

    // Assert
    expect(props.onRegister).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: "drug_price",
        version: "2026-04",
        region: "東京都",
        effective_date: "2026-04-01",
        store_ids: ["store-a", "store-b"],
      }),
    );
  });

  it("成功確定後は送信済みの失敗理由が消去される", async () => {
    const user = userEvent.setup();
    const props = {
      rollouts,
      actionError: null,
      isWorking: false,
      onRegister: vi.fn(),
      onApplied: vi.fn(),
      onFailed: vi.fn(),
      onRetry: vi.fn(),
    };
    const { rerender } = render(<ReimbursementMasterRolloutsWorkspace {...props} />);

    // Arrange: 失敗理由を入れて送信する。
    await user.type(screen.getByRole("textbox", { name: "失敗理由（store-c）" }), "回線エラー");
    await user.click(screen.getByRole("button", { name: "配信失敗にする" }));

    // Act: 適用記録が失敗に変わる（成功確定）と入力欄が消える。
    const failedRollouts = [
      {
        ...rollouts[0],
        store_applications: (rollouts[0].store_applications ?? []).map((application) =>
          application.id === "application-c"
            ? { ...application, status: "failed" as const }
            : { ...application },
        ),
      },
      rollouts[1],
    ];
    rerender(
      <ReimbursementMasterRolloutsWorkspace
        rollouts={failedRollouts}
        actionError={null}
        isWorking={false}
        onRegister={vi.fn()}
        onApplied={vi.fn()}
        onFailed={vi.fn()}
        onRetry={vi.fn()}
      />,
    );

    // Assert: 失敗状態では理由入力欄自体がない。
    expect(screen.queryByRole("textbox", { name: "失敗理由（store-c）" })).not.toBeInTheDocument();

    // Act: 再配信で適用予定に戻ると入力欄は空で復帰する。
    rerender(
      <ReimbursementMasterRolloutsWorkspace
        rollouts={rollouts}
        actionError={null}
        isWorking={false}
        onRegister={vi.fn()}
        onApplied={vi.fn()}
        onFailed={vi.fn()}
        onRetry={vi.fn()}
      />,
    );
    expect(screen.getByRole("textbox", { name: "失敗理由（store-c）" })).toHaveValue("");
  });

  it("AC-01/AC-03: 適用予定への適用・失敗記録と失敗店舗の再配信を対象ごとに通知する", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Assert: 失敗理由が空の間は配信失敗にできない。
    const failButton = screen.getByRole("button", { name: "配信失敗にする" });
    expect(failButton).toBeDisabled();

    // Act: 対象店舗の失敗理由を入れて適用予定の店舗を配信失敗にする。
    await user.type(screen.getByRole("textbox", { name: "失敗理由（store-c）" }), "回線エラー");
    expect(failButton).toBeEnabled();
    await user.click(failButton);

    // Assert
    expect(props.onFailed).toHaveBeenCalledWith(
      expect.objectContaining({
        rolloutId: "rollout-tokyo",
        applicationId: "application-c",
        body: { failure_reason: "回線エラー" },
      }),
    );
    // 送信直後（結果未確定）は入力が残り、失敗時に再送できる。
    expect(screen.getByRole("textbox", { name: "失敗理由（store-c）" })).toHaveValue("回線エラー");

    // Act: 適用予定の店舗を適用済みにする。
    await user.click(screen.getByRole("button", { name: "適用済みにする" }));

    // Assert
    expect(props.onApplied).toHaveBeenCalledWith(
      expect.objectContaining({ rolloutId: "rollout-tokyo", applicationId: "application-c" }),
    );

    // Act: 配信失敗の店舗だけ再配信できる。
    await user.click(screen.getByRole("button", { name: "再配信する" }));

    // Assert
    expect(props.onRetry).toHaveBeenCalledWith(
      expect.objectContaining({ rolloutId: "rollout-tokyo", applicationId: "application-b" }),
    );
  });
});
