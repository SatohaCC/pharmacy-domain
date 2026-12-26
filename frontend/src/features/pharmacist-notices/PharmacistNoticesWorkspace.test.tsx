import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { groupNoticesByMovement, PharmacistNoticesWorkspace } from "./PharmacistNoticesWorkspace";
import type { PharmacistNotice } from "./schemas";

const notices: PharmacistNotice[] = [
  {
    id: "notice-bureau",
    staff_id: "staff-link-1",
    store_id: "store-1",
    movement_kind: "transfer",
    recipient_kind: "regional_bureau",
    recipient: "地方厚生局",
    effective_date: "2026-04-01",
    submission_deadline: "2026-04-30",
    status: "submitted",
    submission_copy_refs: ["bureau-copy-1"],
    submitted_at: "2026-04-10T00:00:00Z",
    accepted_at: null,
    returned_at: null,
    return_reason: null,
    history: ["submitted"],
    is_accepted: false,
  },
  {
    id: "notice-center",
    staff_id: "staff-link-1",
    store_id: "store-1",
    movement_kind: "transfer",
    recipient_kind: "health_center",
    recipient: "保健所",
    effective_date: "2026-04-01",
    submission_deadline: "2026-04-30",
    status: "preparing",
    submission_copy_refs: [],
    submitted_at: null,
    accepted_at: null,
    returned_at: null,
    return_reason: null,
    history: [],
    is_accepted: false,
  },
];

const storeOptions = [{ value: "store-1", label: "さくら本店" }];
const staffOptions = [{ value: "staff-link-1", label: "山田 花子（yamada）" }];

describe("PharmacistNoticesWorkspace", () => {
  it("同一異動の複数提出先を束ねて宛先ごとの状態と操作を表示する", async () => {
    const user = userEvent.setup();

    // Assert: グループ化の前提として同一異動に2件が束ねられる。
    const groups = groupNoticesByMovement(notices);
    expect(groups).toHaveLength(1);
    expect(groups[0]?.notices).toHaveLength(2);

    const onTransition = vi.fn();
    render(
      <PharmacistNoticesWorkspace
        storeId="store-1"
        staffId="staff-link-1"
        storeOptions={storeOptions}
        staffOptions={staffOptions}
        staffLabels={{ "staff-link-1": "山田 花子（yamada）" }}
        notices={notices}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onStaffIdChange={vi.fn()}
        onDraft={vi.fn()}
        onTransition={onTransition}
      />,
    );

    expect(
      screen.getByText(/対象者: 山田 花子（yamada） 異動: transfer 発生日: 2026-04-01/),
    ).toBeInTheDocument();
    expect(screen.getByText(/提出先: 地方厚生局.*状態: submitted/)).toBeInTheDocument();
    expect(screen.getByText(/提出先: 保健所.*状態: preparing/)).toBeInTheDocument();
    expect(screen.getByText(/提出控え: bureau-copy-1/)).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "店舗ID" })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "スタッフID" })).not.toBeInTheDocument();

    // Act: 提出控えを指定して地方厚生局分を提出する。
    await user.clear(screen.getByRole("textbox", { name: "提出控え参照" }));
    await user.type(screen.getByRole("textbox", { name: "提出控え参照" }), "bureau-copy-2");
    await user.click(screen.getAllByRole("button", { name: "提出する" })[0] as HTMLElement);

    // Assert
    expect(onTransition).toHaveBeenCalledWith(
      "notice-bureau",
      "submit",
      expect.objectContaining({ submission_copy_refs: ["bureau-copy-2"] }),
    );

    // Act: 受理確認は宛先ごとに独立して通知される。
    await user.click(screen.getAllByRole("button", { name: "受理を確認する" })[1] as HTMLElement);
    expect(onTransition).toHaveBeenCalledWith("notice-center", "accept");
  });

  it("届出の下書き作成操作を渡し、店舗・スタッフ未選択時は抑止する", async () => {
    const user = userEvent.setup();
    const onDraft = vi.fn();
    const view = render(
      <PharmacistNoticesWorkspace
        storeId=""
        staffId=""
        storeOptions={storeOptions}
        staffOptions={staffOptions}
        notices={[]}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onStaffIdChange={vi.fn()}
        onDraft={onDraft}
        onTransition={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "届出の下書きを作成する" }));
    expect(onDraft).not.toHaveBeenCalled();
    expect(screen.getByText("対象店舗を選択してください。")).toBeVisible();
    expect(screen.getByText("対象スタッフを選択してください。")).toBeVisible();

    view.rerender(
      <PharmacistNoticesWorkspace
        storeId="store-1"
        staffId="staff-link-1"
        storeOptions={storeOptions}
        staffOptions={staffOptions}
        notices={[]}
        actionError={null}
        isWorking={false}
        onStoreIdChange={vi.fn()}
        onStaffIdChange={vi.fn()}
        onDraft={onDraft}
        onTransition={vi.fn()}
      />,
    );
    await user.click(screen.getByRole("button", { name: "届出の下書きを作成する" }));

    expect(onDraft).toHaveBeenCalledWith(
      expect.objectContaining({
        staff_id: "staff-link-1",
        store_id: "store-1",
        movement_kind: "transfer",
        recipient_kind: "regional_bureau",
        recipient: "地方厚生局",
        effective_date: "2026-04-01",
        submission_deadline: "2026-04-30",
      }),
    );
  });

  it("参照専用モードでは書込操作を表示せず、詳細表示を通知する", async () => {
    const user = userEvent.setup();
    const onSelectNotice = vi.fn();
    render(
      <PharmacistNoticesWorkspace
        storeId="store-1"
        staffId="staff-link-1"
        notices={notices}
        actionError={null}
        isWorking={false}
        readOnly
        viewerNotice="閲覧専用です。"
        selectedNotice={notices[0]}
        onSelectNotice={onSelectNotice}
        onStoreIdChange={vi.fn()}
        onStaffIdChange={vi.fn()}
      />,
    );

    expect(screen.getByText("閲覧専用モード")).toBeVisible();
    expect(screen.getByText(/提出先: 地方厚生局.*状態: submitted/)).toBeInTheDocument();
    expect(screen.getByText(/提出先: 保健所.*状態: preparing/)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "届出の下書きを作成する" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "提出する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "受理を確認する" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "差戻す" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("薬剤師異動届出の詳細")).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "詳細を表示する" })[0] as HTMLElement);
    expect(onSelectNotice).toHaveBeenCalledWith("notice-bureau");
  });
});
