import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import {
  groupRecognitionsByKind,
  PharmacyRecognitionsWorkspace,
} from "./PharmacyRecognitionsWorkspace";
import type { PharmacyRecognition } from "./schemas";

const recognitions: PharmacyRecognition[] = [
  {
    id: "recognition-regional-old",
    store_id: "store-1",
    corporation_id: "corp-a",
    kind: "regional_partnership",
    authority: "都道府県知事",
    valid_from: "2026-04-01",
    valid_to: "2028-04-01",
    status: "confirmed",
    predecessor_id: null,
    recorded_at: "2026-04-01T00:00:00Z",
    evidence: "認定通知書確認済み",
    recorded_by: "admin-1",
  },
  {
    id: "recognition-regional-renewal",
    store_id: "store-1",
    corporation_id: "corp-a",
    kind: "regional_partnership",
    authority: "都道府県知事",
    valid_from: "2028-04-01",
    valid_to: "2030-04-01",
    status: "application_pending",
    predecessor_id: "recognition-regional-old",
    recorded_at: "2028-01-01T00:00:00Z",
    evidence: "更新申請書控え",
    recorded_by: "admin-1",
  },
  {
    id: "recognition-health",
    store_id: "store-1",
    corporation_id: "corp-a",
    kind: "health_promotion_support",
    authority: "都道府県知事",
    valid_from: "2026-04-01",
    valid_to: null,
    status: "confirmed",
    predecessor_id: null,
    recorded_at: "2026-04-01T00:00:00Z",
    evidence: null,
    recorded_by: "admin-1",
  },
];

function renderWorkspace(
  overrides: Partial<Parameters<typeof PharmacyRecognitionsWorkspace>[0]> = {},
) {
  const props = {
    storeId: "store-1",
    asOf: "",
    recognitions,
    actionError: null,
    isWorking: false,
    isLoadingList: false,
    onStoreIdChange: vi.fn(),
    onAsOfChange: vi.fn(),
    onRegister: vi.fn(),
    onUpdate: vi.fn(),
    onConfirm: vi.fn(),
    ...overrides,
  };
  render(<PharmacyRecognitionsWorkspace {...props} />);
  return props;
}

describe("PharmacyRecognitionsWorkspace", () => {
  it("新旧の認定期間と根拠を認定区分別に表示し、申請中を区別する", () => {
    // Assert: 同一区分の新旧認定が束ねられ、別区分も並ぶ。
    const groups = groupRecognitionsByKind(recognitions);
    expect(groups.map((group) => group.key)).toEqual([
      "regional_partnership",
      "health_promotion_support",
    ]);

    renderWorkspace();

    expect(screen.getByText(/認定区分: 地域連携薬局（regional_partnership）/)).toBeInTheDocument();
    expect(screen.getByText(/認定区分: 健康増進支援薬局（健康サポート薬局）/)).toBeInTheDocument();
    // 旧認定と更新申請中の新認定の期間・根拠が確認できる。
    expect(screen.getByText(/2026-04-01 〜 2028-04-01/)).toBeInTheDocument();
    expect(screen.getByText(/2028-04-01 〜 2030-04-01/)).toBeInTheDocument();
    expect(screen.getByText(/根拠: 更新申請書控え/)).toBeInTheDocument();
    expect(screen.getByText(/状態: 申請中/)).toBeInTheDocument();
    expect(screen.getAllByText(/状態: 認定確認済み/)).toHaveLength(2);
  });

  it("申請中の認定の登録操作を渡す", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Act
    await user.type(screen.getByRole("textbox", { name: "認定機関" }), "都道府県知事");
    await user.click(screen.getByRole("button", { name: "薬局認定を登録する" }));

    // Assert: 既定では申請中として登録され、認定として有効に扱わない前提が渡される。
    expect(props.onRegister).toHaveBeenCalledWith(
      expect.objectContaining({
        storeId: "store-1",
        body: expect.objectContaining({
          kind: "regional_partnership",
          authority: "都道府県知事",
          valid_from: "2026-04-01",
          status: "application_pending",
        }),
      }),
    );
  });

  it("更新前の認定を更新元に指定して更新申請を通知する", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Act
    await user.selectOptions(screen.getByRole("combobox", { name: "更新元認定" }), [
      "recognition-regional-renewal",
    ]);
    await user.type(screen.getByRole("textbox", { name: "認定機関" }), "都道府県知事");
    await user.click(screen.getByRole("button", { name: "薬局認定を登録する" }));

    // Assert
    expect(props.onRegister).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({ predecessor_id: "recognition-regional-renewal" }),
      }),
    );
  });

  it("更新元認定の選択肢は同一区分かつ後継未登録の認定に絞られる", () => {
    renderWorkspace();

    // Assert: 後継登録済みの旧認定と別区分の認定は選択肢に出ない。
    const select = screen.getByRole("combobox", { name: "更新元認定" });
    const values = Array.from(select.querySelectorAll("option")).map(
      (option) => (option as HTMLOptionElement).value,
    );
    expect(values).toEqual(["", "recognition-regional-renewal"]);
  });

  it("申請中の認定の認定確認は登録フォームの共有値で上書きせず対象認定のまま通知する", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Arrange: 登録フォームに別値を入力しても確認操作へは混入しない
    await user.type(screen.getByLabelText("認定機関"), "別の認定機関");
    await user.type(screen.getByLabelText("認定期間終了日"), "2029-03-31");
    await user.type(screen.getByLabelText("根拠メモ"), "別の根拠メモ");

    // Act
    await user.click(screen.getByRole("button", { name: "認定を確認する" }));

    // Assert
    expect(props.onConfirm).toHaveBeenCalledWith({
      storeId: "store-1",
      recognitionId: "recognition-regional-renewal",
      body: {},
    });
  });

  it("改訂は対象認定の現在値を読み込み、変えていない期間と状態を保持して通知する", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Act: 旧認定の改訂ボタンを押すと現在値がフォームへ読み込まれる（この時点では送信しない）。
    await user.click(
      screen.getAllByRole("button", { name: "この認定を改訂する" })[0] as HTMLElement,
    );
    expect(props.onUpdate).not.toHaveBeenCalled();
    expect(screen.getByRole("textbox", { name: "認定機関" })).toHaveValue("都道府県知事");
    expect(screen.getByRole("combobox", { name: "状態" })).toHaveValue("confirmed");

    // Act: 認定機関だけ変えて改訂を確定する。
    await user.clear(screen.getByRole("textbox", { name: "認定機関" }));
    await user.type(screen.getByRole("textbox", { name: "認定機関" }), "都道府県知事（改訂）");
    await user.click(screen.getByRole("button", { name: "改訂を確定する" }));

    // Assert: 期間・状態は対象認定の現在値のまま送られる。
    expect(props.onUpdate).toHaveBeenCalledWith({
      storeId: "store-1",
      recognitionId: "recognition-regional-old",
      body: {
        authority: "都道府県知事（改訂）",
        valid_from: "2026-04-01",
        valid_to: "2028-04-01",
        status: "confirmed",
        evidence: "認定通知書確認済み",
      },
    });
    expect(props.onRegister).not.toHaveBeenCalled();
  });

  it("一覧の読込中はフォームを残したまま読込表示を出す", () => {
    renderWorkspace({ isLoadingList: true });

    // Assert: 入力欄は残り、一覧の位置に読込表示が出る。
    expect(screen.getByRole("textbox", { name: "店舗ID" })).toBeInTheDocument();
    expect(screen.getByText("薬局認定を読み込み中…")).toBeInTheDocument();
  });

  it("改訂をやめると登録モードに戻る", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Act
    await user.click(
      screen.getAllByRole("button", { name: "この認定を改訂する" })[0] as HTMLElement,
    );
    await user.click(screen.getByRole("button", { name: "改訂をやめる" }));

    // Assert
    expect(screen.getByRole("button", { name: "薬局認定を登録する" })).toBeInTheDocument();
    expect(props.onUpdate).not.toHaveBeenCalled();
  });
});
