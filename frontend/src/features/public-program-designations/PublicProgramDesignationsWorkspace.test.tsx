import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import {
  groupDesignationsByKind,
  PublicProgramDesignationsWorkspace,
} from "./PublicProgramDesignationsWorkspace";
import type { PublicProgramDesignation } from "./schemas";

const designations: PublicProgramDesignation[] = [
  {
    id: "designation-assistance",
    store_id: "store-1",
    corporation_id: "corp-a",
    kind: "public_assistance",
    number: "生活保護001",
    authority: "東京都福祉保健局",
    valid_from: "2026-04-01",
    valid_to: null,
    confirmed: true,
    predecessor_id: null,
    recorded_at: "2026-04-01T00:00:00Z",
    evidence: "指定書確認済み",
    recorded_by: "admin-1",
  },
  {
    id: "designation-workers",
    store_id: "store-1",
    corporation_id: "corp-a",
    kind: "workers_compensation",
    number: "労災002",
    authority: "労働基準監督署",
    valid_from: "2026-04-01",
    valid_to: "2027-03-31",
    confirmed: true,
    predecessor_id: null,
    recorded_at: "2026-04-01T00:00:00Z",
    evidence: null,
    recorded_by: "admin-1",
  },
];

function renderWorkspace(
  overrides: Partial<Parameters<typeof PublicProgramDesignationsWorkspace>[0]> = {},
) {
  const props = {
    storeId: "store-1",
    asOf: "2026-04-15",
    designations,
    actionError: null,
    isWorking: false,
    onStoreIdChange: vi.fn(),
    onAsOfChange: vi.fn(),
    onRegister: vi.fn(),
    onUpdate: vi.fn(),
    ...overrides,
  };
  render(<PublicProgramDesignationsWorkspace {...props} />);
  return props;
}

describe("PublicProgramDesignationsWorkspace", () => {
  it("複数制度を制度別にまとめ、基準日時点で有効な指定を表示する", () => {
    // Assert: グループ化の前提として同一店舗に2制度が束ねられる。
    const groups = groupDesignationsByKind(designations);
    expect(groups).toHaveLength(2);
    expect(groups.map((group) => group.key)).toEqual(["public_assistance", "workers_compensation"]);

    renderWorkspace();

    expect(screen.getByText(/制度: 生活保護（public_assistance）/)).toBeInTheDocument();
    expect(screen.getByText(/制度: 労災（workers_compensation）/)).toBeInTheDocument();
    expect(screen.getByText(/指定番号: 生活保護001/)).toBeInTheDocument();
    expect(screen.getByText(/指定番号: 労災002/)).toBeInTheDocument();
    expect(screen.getByDisplayValue("2026-04-15")).toBeInTheDocument();
  });

  it("制度別の指定登録操作を渡す", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Act
    await user.type(screen.getByRole("textbox", { name: "指定番号" }), "介護003");
    await user.type(screen.getByRole("textbox", { name: "根拠機関" }), "区役所");
    await user.click(screen.getByRole("button", { name: "公費指定を登録する" }));

    // Assert
    expect(props.onRegister).toHaveBeenCalledWith(
      expect.objectContaining({
        storeId: "store-1",
        body: expect.objectContaining({
          kind: "public_assistance",
          number: "介護003",
          authority: "区役所",
          valid_from: "2026-04-01",
          confirmed: true,
        }),
      }),
    );
  });

  it("指定の改訂を対象指定ごとに通知する", async () => {
    const user = userEvent.setup();
    const props = renderWorkspace();

    // Act
    await user.type(screen.getByRole("textbox", { name: "指定番号" }), "生活保護001改");
    await user.type(screen.getByRole("textbox", { name: "根拠機関" }), "東京都福祉保健局");
    await user.click(
      screen.getAllByRole("button", { name: "この指定を改訂する" })[0] as HTMLElement,
    );

    // Assert
    expect(props.onUpdate).toHaveBeenCalledWith({
      storeId: "store-1",
      designationId: "designation-assistance",
      body: expect.objectContaining({ number: "生活保護001改", confirmed: true }),
    });
  });
});
