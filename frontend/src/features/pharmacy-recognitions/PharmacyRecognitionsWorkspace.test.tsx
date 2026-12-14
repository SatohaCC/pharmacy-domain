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
      "recognition-regional-old",
    ]);
    await user.type(screen.getByRole("textbox", { name: "認定機関" }), "都道府県知事");
    await user.click(screen.getByRole("button", { name: "薬局認定を登録する" }));

    // Assert
    expect(props.onRegister).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({ predecessor_id: "recognition-regional-old" }),
      }),
    );
  });

  it("申請中の認定の認定確認を対象認定ごとに通知する", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Act
    await user.click(screen.getByRole("button", { name: "認定を確認する" }));

    // Assert
    expect(props.onConfirm).toHaveBeenCalledWith(
      expect.objectContaining({ recognitionId: "recognition-regional-renewal" }),
    );
  });

  it("認定の改訂を対象認定ごとに通知する", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Act
    await user.type(screen.getByRole("textbox", { name: "認定機関" }), "都道府県知事（改訂）");
    await user.click(
      screen.getAllByRole("button", { name: "この認定を改訂する" })[0] as HTMLElement,
    );

    // Assert
    expect(props.onUpdate).toHaveBeenCalledWith({
      storeId: "store-1",
      recognitionId: "recognition-regional-old",
      body: expect.objectContaining({ authority: "都道府県知事（改訂）" }),
    });
  });
});
