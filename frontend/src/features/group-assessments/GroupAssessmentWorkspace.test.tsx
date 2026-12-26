import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { GroupAssessmentWorkspace } from "./GroupAssessmentWorkspace";
import type { FourPointSet, GroupAssessmentItem } from "./schemas";

const assessment: GroupAssessmentItem = {
  id: "ga-1",
  regime_version: "2026-04",
  basis_date: "2026-04-01",
  target_corporation_ids: ["corp-a", "corp-b"],
  member_corporation_ids: ["corp-a", "corp-b"],
  status: "confirmed",
  created_at: "2026-04-02T00:00:00Z",
  confirmed_at: "2026-04-03T00:00:00Z",
  confirmed_by: "vendor-1",
  evidence: "関係図を確認",
  recorded_by: "vendor-1",
};

const fourPoint: FourPointSet = {
  store_id: "store-1",
  as_of: "2026-04-01",
  recorded_as_of: null,
  opener_corporation_id: "corp-a",
  opener_corporation_name: "開設法人",
  managing_pharmacist_staff_id: null,
  managing_pharmacist_name: null,
  insurance_pharmacy_code: null,
  confirmed_facility_standards: [],
};

describe("GroupAssessmentWorkspace", () => {
  it("利用可能店舗の選択と一覧にない過去店舗の照会を両方使える", async () => {
    const user = userEvent.setup();
    const onSearchFourPoint = vi.fn();
    render(
      <GroupAssessmentWorkspace
        assessments={[]}
        isLoading={false}
        confirmError={null}
        fourPoint={null}
        fourPointError={null}
        onConfirm={vi.fn()}
        onSearchFourPoint={onSearchFourPoint}
        isConfirming={false}
        storeOptions={[{ value: "store-1", label: "さくら本店" }]}
      />,
    );

    const search = screen.getByRole("button", { name: "4点セットを表示する" });
    expect(search).toBeDisabled();
    await user.click(screen.getByRole("combobox", { name: "店舗" }));
    await user.click(await screen.findByRole("option", { name: "さくら本店" }));
    await user.click(search);
    expect(onSearchFourPoint).toHaveBeenLastCalledWith("store-1", "2026-04-01");

    await user.click(screen.getByRole("checkbox", { name: "調剤実施日時点の店舗が一覧にない" }));
    await user.type(screen.getByRole("textbox", { name: "店舗ID" }), "historical-store");
    await user.click(search);
    expect(onSearchFourPoint).toHaveBeenLastCalledWith("historical-store", "2026-04-01");
  });

  it("確定操作と履歴・4点セットを表示する", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    const onSearchFourPoint = vi.fn();
    render(
      <GroupAssessmentWorkspace
        assessments={[assessment]}
        isLoading={false}
        confirmError={null}
        fourPoint={fourPoint}
        fourPointError={null}
        onConfirm={onConfirm}
        onSearchFourPoint={onSearchFourPoint}
        isConfirming={false}
      />,
    );

    expect(screen.getByText("結果メンバー: corp-a, corp-b")).toBeInTheDocument();
    expect(screen.getByText("開設者: 開設法人")).toBeInTheDocument();

    await user.clear(screen.getByRole("textbox", { name: "対象法人ID" }));
    await user.type(screen.getByRole("textbox", { name: "対象法人ID" }), "corp-a, corp-b");
    await user.clear(screen.getByRole("textbox", { name: "根拠" }));
    await user.type(screen.getByRole("textbox", { name: "根拠" }), "関係図を確認");
    await user.click(screen.getByRole("button", { name: "確定する" }));
    expect(onConfirm).not.toHaveBeenCalled();
    const onConfirmDialog = await screen.findByRole("dialog", { name: "同一グループ判定を確定" });
    await user.click(within(onConfirmDialog).getByRole("button", { name: "キャンセル" }));
    expect(onConfirm).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "確定する" }));
    await user.click(
      within(await screen.findByRole("dialog", { name: "同一グループ判定を確定" })).getByRole(
        "button",
        { name: "確認して進む" },
      ),
    );
    expect(onConfirm).toHaveBeenCalledWith({
      regime_version: "2026-04",
      basis_date: "2026-04-01",
      target_corporation_ids: ["corp-a", "corp-b"],
      evidence: "関係図を確認",
    });
  });
});
