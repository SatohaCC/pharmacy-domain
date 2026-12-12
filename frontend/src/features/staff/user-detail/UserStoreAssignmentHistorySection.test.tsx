import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AssignmentHistoryEntry } from "./assignmentHistory";
import { UserStoreAssignmentHistorySection } from "./UserStoreAssignmentHistorySection";

const today = "2026-04-15";

function entry(overrides: Partial<AssignmentHistoryEntry>): AssignmentHistoryEntry {
  return {
    id: "rel-1",
    storeId: "store-1",
    storeName: "渋谷本店",
    category: "regular",
    validFrom: "2026-04-01",
    validTo: null,
    effectiveValidTo: null,
    cancelled: false,
    revisionCount: 2,
    ...overrides,
  };
}

const ended = entry({
  id: "rel-ended",
  storeName: "旧店舗",
  validFrom: "2024-04-01",
  validTo: "2025-04-01",
  revisionCount: 1,
});
const active = entry({ id: "rel-active" });
const scheduled = entry({
  id: "rel-scheduled",
  storeName: "新店舗",
  validFrom: "2026-05-01",
  revisionCount: 1,
});
const cancelled = entry({
  id: "rel-cancelled",
  storeName: "誤登録店舗",
  validFrom: "2026-04-01",
  cancelled: true,
  revisionCount: 3,
});

const appointments = [
  {
    id: "appt-1",
    storeId: "store-1",
    storeName: "渋谷本店",
    validFrom: "2025-10-01",
    validTo: null,
  },
];

afterEach(() => {
  cleanup();
});

describe("Issue #416 TC-08: 配属履歴年表セクション", () => {
  it("過去・現在・予定の件数と店舗名を表示し就任歴を配属件数に数えない", () => {
    // Arrange / Act
    render(
      <UserStoreAssignmentHistorySection
        entries={[ended, active, scheduled, cancelled]}
        appointments={appointments}
        today={today}
        canEdit={false}
      />,
    );

    // Assert
    expect(screen.getByText("配属中 1件 / 予定 1件 / 終了 1件 / 取消済み 1件")).toBeInTheDocument();
    expect(screen.getByText("旧店舗")).toBeInTheDocument();
    expect(screen.getByText("新店舗")).toBeInTheDocument();
    // 取消済みは既定で表示せず、就任歴は店舗名と就任期間を読み取り専用で併記する
    expect(screen.queryByText("誤登録店舗")).not.toBeInTheDocument();
    expect(screen.getByText("管理薬剤師就任歴")).toBeInTheDocument();
    expect(screen.getByText("2025-10-01 ～ 無期限")).toBeInTheDocument();
  });

  it("状態フィルタと並び順で表示行を切り替え取消表示で取消済みを確認できる", async () => {
    // Arrange
    const user = userEvent.setup();
    render(
      <UserStoreAssignmentHistorySection
        entries={[ended, active, scheduled]}
        today={today}
        canEdit={false}
      />,
    );

    // Act: 既定は開始日の新しい順
    const table = screen.getByRole("table");
    expect(
      within(table)
        .getAllByRole("row")
        .map((row) => row.textContent),
    ).toEqual([
      expect.stringContaining("店舗名"),
      expect.stringContaining("新店舗"),
      expect.stringContaining("渋谷本店"),
      expect.stringContaining("旧店舗"),
    ]);

    // Act: 状態フィルタで配属中だけにする
    await user.click(screen.getByRole("combobox", { name: "状態で絞り込み" }));
    await user.click(await screen.findByRole("option", { name: "配属中" }));

    // Assert
    expect(screen.getByText("渋谷本店")).toBeInTheDocument();
    expect(screen.queryByText("旧店舗")).not.toBeInTheDocument();
    expect(screen.queryByText("新店舗")).not.toBeInTheDocument();
  });

  it("取消済み表示を有効にすると取消済み行と状態が表示される", async () => {
    // Arrange
    const user = userEvent.setup();
    render(
      <UserStoreAssignmentHistorySection
        entries={[active, cancelled]}
        today={today}
        canEdit
        onCorrect={vi.fn()}
        onEnd={vi.fn()}
        onChange={vi.fn()}
        onCancel={vi.fn()}
      />,
    );

    // Act
    await user.click(screen.getByRole("checkbox", { name: "取消済みも表示" }));

    // Assert
    expect(screen.getByText("誤登録店舗")).toBeInTheDocument();
    expect(screen.getByText("取消済み")).toBeInTheDocument();
    // 取消済み行には配属変更操作を出さない
    expect(screen.getAllByRole("button", { name: "配属を訂正" })).toHaveLength(1);
  });

  it("改訂ボタンを押すと記録日時・記録者を含む各版を展開できる", async () => {
    // Arrange
    const user = userEvent.setup();
    const onLoadRevisions = vi.fn(async () => [
      {
        id: "rev-1",
        recordedAt: "2026-04-10T09:00:00+09:00",
        recordedBy: "admin-1",
        storeName: "渋谷本店",
        category: "regular",
        validFrom: "2026-04-01",
        validTo: null,
        cancelled: false,
      },
      {
        id: "rev-2",
        recordedAt: "2026-04-12T09:00:00+09:00",
        recordedBy: "admin-2",
        storeName: "渋谷本店",
        category: "support",
        validFrom: "2026-04-01",
        validTo: "2026-05-01",
        cancelled: true,
      },
    ]);
    render(
      <UserStoreAssignmentHistorySection
        entries={[active]}
        today={today}
        canEdit={false}
        onLoadRevisions={onLoadRevisions}
      />,
    );

    // Act
    await user.click(screen.getByRole("button", { name: "改訂 2件" }));

    // Assert
    expect(onLoadRevisions).toHaveBeenCalledWith(active);
    expect(await screen.findByText(/2026-04-10T09:00:00\+09:00/)).toBeInTheDocument();
    expect(screen.getByText(/admin-1/)).toBeInTheDocument();
    expect(screen.getByText(/2026-04-12T09:00:00\+09:00.*\/ 取消/)).toBeInTheDocument();
  });

  it("法人一般者には配属変更操作が出ず、管理者には操作コールバックを呼べる", async () => {
    // Arrange
    const user = userEvent.setup();
    const onCorrect = vi.fn();
    const onCancel = vi.fn();
    const { rerender } = render(
      <UserStoreAssignmentHistorySection
        entries={[active]}
        today={today}
        canEdit={false}
        onCorrect={onCorrect}
        onCancel={onCancel}
      />,
    );
    expect(screen.queryByRole("button", { name: "配属を訂正" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "配属を取り消す" })).not.toBeInTheDocument();

    // Act
    rerender(
      <UserStoreAssignmentHistorySection
        entries={[active]}
        today={today}
        canEdit
        onCorrect={onCorrect}
        onCancel={onCancel}
      />,
    );
    await user.click(screen.getByRole("button", { name: "配属を訂正" }));
    await user.click(screen.getByRole("button", { name: "配属を取り消す" }));

    // Assert
    expect(onCorrect).toHaveBeenCalledWith(active);
    expect(onCancel).toHaveBeenCalledWith(active);
  });

  it("最終在籍日と在籍期間を表示し終了日なしは無期限と表示する", () => {
    // Arrange / Act
    render(
      <UserStoreAssignmentHistorySection
        entries={[
          entry({ id: "rel-year", validFrom: "2025-04-01", validTo: "2026-04-01" }),
          entry({ id: "rel-open", storeName: "新店舗", validFrom: "2026-05-01" }),
        ]}
        today={today}
        canEdit={false}
      />,
    );

    // Assert
    expect(screen.getByText("2025-04-01 ～ 2026-03-31")).toBeInTheDocument();
    expect(screen.getByText("1年0ヶ月")).toBeInTheDocument();
    expect(screen.getByText("2026-05-01 ～ 無期限")).toBeInTheDocument();
  });

  it("並び順を古い順に切り替えると行の順序が逆転する", async () => {
    // Arrange
    const user = userEvent.setup();
    render(
      <UserStoreAssignmentHistorySection
        entries={[ended, active, scheduled]}
        today={today}
        canEdit={false}
      />,
    );

    // Act
    await user.click(screen.getByRole("combobox", { name: "並び順" }));
    await user.click(await screen.findByRole("option", { name: "古い順" }));

    // Assert
    const table = screen.getByRole("table");
    expect(
      within(table)
        .getAllByRole("row")
        .map((row) => row.textContent),
    ).toEqual([
      expect.stringContaining("店舗名"),
      expect.stringContaining("旧店舗"),
      expect.stringContaining("渋谷本店"),
      expect.stringContaining("新店舗"),
    ]);
  });

  it("改訂の取得に失敗するとエラーを表示する", async () => {
    // Arrange
    const user = userEvent.setup();
    const onLoadRevisions = vi.fn(async () => {
      throw new Error("network error");
    });
    render(
      <UserStoreAssignmentHistorySection
        entries={[active]}
        today={today}
        canEdit={false}
        onLoadRevisions={onLoadRevisions}
      />,
    );

    // Act
    await user.click(screen.getByRole("button", { name: "改訂 2件" }));

    // Assert
    expect(await screen.findByText("改訂履歴を取得できませんでした。")).toBeInTheDocument();
  });

  it("展開中に改訂数が変わると古いキャッシュを自動で再取得する", async () => {
    // Arrange
    const user = userEvent.setup();
    const onLoadRevisions = vi
      .fn()
      .mockResolvedValueOnce([
        {
          id: "rev-1",
          recordedAt: "2026-04-10T09:00:00+09:00",
          recordedBy: "admin-1",
          storeName: "渋谷本店",
          category: "regular",
          validFrom: "2026-04-01",
          validTo: null,
          cancelled: false,
        },
      ])
      .mockResolvedValueOnce([
        {
          id: "rev-1",
          recordedAt: "2026-04-10T09:00:00+09:00",
          recordedBy: "admin-9",
          storeName: "渋谷本店",
          category: "regular",
          validFrom: "2026-04-01",
          validTo: null,
          cancelled: false,
        },
      ]);
    const { rerender } = render(
      <UserStoreAssignmentHistorySection
        entries={[active]}
        today={today}
        canEdit={false}
        onLoadRevisions={onLoadRevisions}
      />,
    );
    await user.click(screen.getByRole("button", { name: "改訂 2件" }));
    expect(await screen.findByText(/admin-1/)).toBeInTheDocument();
    expect(onLoadRevisions).toHaveBeenCalledTimes(1);

    // Act: 訂正後に改訂数が増えた行へ差し替える（展開したまま操作はしない）
    rerender(
      <UserStoreAssignmentHistorySection
        entries={[{ ...active, revisionCount: 3 }]}
        today={today}
        canEdit={false}
        onLoadRevisions={onLoadRevisions}
      />,
    );

    // Assert: 読み込み中のまま止まらず、新しい版で再取得される
    expect(await screen.findByText(/admin-9/)).toBeInTheDocument();
    expect(onLoadRevisions).toHaveBeenCalledTimes(2);
  });

  it("配属と就任歴が無い場合は空表示にし店舗名が無い行は店舗IDで代替する", () => {
    // Arrange / Act
    render(
      <UserStoreAssignmentHistorySection
        entries={[entry({ id: "rel-noname", storeName: null })]}
        today={today}
        canEdit={false}
      />,
    );
    expect(screen.getByText("store-1")).toBeInTheDocument();
    expect(screen.getByText("管理薬剤師の就任歴はありません。")).toBeInTheDocument();

    cleanup();
    render(<UserStoreAssignmentHistorySection entries={[]} today={today} canEdit={false} />);
    expect(screen.getByText("表示する配属履歴はありません。")).toBeInTheDocument();
  });

  it("登録・終了・異動のコールバックを呼び出し変更中は操作を無効化する", async () => {
    // Arrange
    const user = userEvent.setup();
    const onRegister = vi.fn();
    const onEnd = vi.fn();
    const onChange = vi.fn();
    const { rerender } = render(
      <UserStoreAssignmentHistorySection
        entries={[active]}
        today={today}
        canEdit
        onRegister={onRegister}
        onEnd={onEnd}
        onChange={onChange}
      />,
    );

    // Act / Assert
    await user.click(screen.getByRole("button", { name: "配属を登録" }));
    await user.click(screen.getByRole("button", { name: "配属を終了" }));
    await user.click(screen.getByRole("button", { name: "異動・切替" }));
    expect(onRegister).toHaveBeenCalledTimes(1);
    expect(onEnd).toHaveBeenCalledWith(active);
    expect(onChange).toHaveBeenCalledWith(active);

    rerender(
      <UserStoreAssignmentHistorySection
        entries={[active]}
        today={today}
        canEdit
        isMutating
        onRegister={onRegister}
        onEnd={onEnd}
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("button", { name: "配属を終了" })).toBeDisabled();
  });

  it("実効終了日で切り詰められた配属は最終在籍日と状態に反映される", () => {
    // Arrange / Act
    render(
      <UserStoreAssignmentHistorySection
        entries={[
          entry({
            id: "rel-transfer",
            validFrom: "2025-04-01",
            effectiveValidTo: "2025-10-01",
          }),
        ]}
        today={today}
        canEdit={false}
      />,
    );

    // Assert
    expect(screen.getByText("2025-04-01 ～ 2025-09-30")).toBeInTheDocument();
    expect(screen.getByText("6ヶ月")).toBeInTheDocument();
    expect(screen.getByText("終了")).toBeInTheDocument();
  });
});
