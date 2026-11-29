import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { ScheduleForm, StorePostingForm } from "./StoreOperationForms";

test("通常と輪番の時間帯を独立して保存する", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn();
  render(
    <ScheduleForm
      schedule={{
        weekly: [{ weekday: 1, intervals: [{ start: "09:00", end: "17:00" }] }],
        rotations: [{ on: "2026-06-01", intervals: [{ start: "10:00", end: "12:00" }] }],
      }}
      pending={false}
      onSave={onSave}
    />,
  );
  const monday = within(screen.getByRole("group", { name: "月曜" }));
  const end = monday.getByRole("textbox", { name: "終了時刻" });

  await user.clear(end);
  await user.type(end, "18:00");
  await user.click(screen.getByRole("button", { name: "営業時間を保存" }));

  expect(onSave).toHaveBeenCalledWith({
    weekly: [{ weekday: 1, intervals: [{ start: "09:00", end: "18:00" }] }],
    exceptions: [],
    rotations: [{ on: "2026-06-01", intervals: [{ start: "10:00", end: "12:00" }] }],
  });
});

test("同じ掲示項目の薬局とウェブの確認結果を別々に送信する", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn();
  render(
    <StorePostingForm
      operations={{ as_of: "2026-06-01", contact: null, schedule: null, postings: null }}
      pending={false}
      onSave={onSave}
    />,
  );
  const item = within(screen.getByRole("group", { name: "開局時間" }));

  await user.click(item.getByRole("checkbox", { name: "自局ウェブサイトの掲載を確認" }));
  await user.click(screen.getByRole("button", { name: "掲示確認を保存" }));

  expect(onSave).toHaveBeenCalledWith({
    kind: "postings",
    body: {
      valid_from: "2026-06-01",
      data: {
        confirmations: expect.arrayContaining([
          {
            topic: "opening_hours",
            premises_confirmed: false,
            website_confirmed: true,
          },
        ]),
      },
    },
  });
});
