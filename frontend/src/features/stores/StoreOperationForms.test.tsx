import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { StoreOperatingHours, StorePostingForm } from "./StoreOperationForms";

test("連絡先と、通常と輪番の時間帯を一度に保存する", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn().mockResolvedValue(true);
  render(
    <StoreOperatingHours
      operations={{
        as_of: "2026-06-01",
        contact: null,
        postings: null,
        schedule: {
          revision: {
            valid_from: "2026-06-01",
            recorded_at: "",
            evidence: null,
            recorded_by: null,
          },
          data: {
            weekly: [{ weekday: 1, intervals: [{ start: "09:00", end: "17:00" }] }],
            rotations: [{ on: "2026-06-01", intervals: [{ start: "10:00", end: "12:00" }] }],
          },
        },
      }}
      pending={false}
      onSave={onSave}
    />,
  );
  const monday = within(screen.getByRole("group", { name: "月曜" }));
  const end = monday.getByRole("textbox", { name: "終了時刻" });
  const phone = screen.getByRole("textbox", { name: "電話番号" });
  const save = screen.getByRole("button", { name: "基本情報を保存" });
  await user.type(phone, "03-1234-5678");
  await user.click(save);
  expect(onSave).toHaveBeenLastCalledWith({
    kind: "basic-operations",
    body: {
      valid_from: "2026-06-01",
      contact: { phone: "03-1234-5678", fax: null, email: null },
    },
  });
  await user.click(save);
  expect(onSave).toHaveBeenCalledTimes(1);

  await user.clear(end);
  await user.type(end, "18:00");
  await user.clear(phone);
  await user.type(phone, "03-7777-8888");
  await user.click(save);

  expect(onSave).toHaveBeenLastCalledWith({
    kind: "basic-operations",
    body: {
      valid_from: "2026-06-01",
      contact: { phone: "03-7777-8888", fax: null, email: null },
      schedule: {
        weekly: [{ weekday: 1, intervals: [{ start: "09:00", end: "18:00" }] }],
        exceptions: [],
        rotations: [{ on: "2026-06-01", intervals: [{ start: "10:00", end: "12:00" }] }],
      },
    },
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
