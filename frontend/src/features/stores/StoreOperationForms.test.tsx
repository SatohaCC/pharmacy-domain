import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { fetchStoreSnapshot, type StoreOperations } from "./detail-api";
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
  const end = monday.getByLabelText(/終了時刻/);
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

  fireEvent.input(end, { target: { value: "18:00" } });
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

test("営業時間と連絡先の入力エラーを止め、24:00 の終了時刻を保存できる", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn().mockResolvedValue(true);
  render(
    <StoreOperatingHours
      operations={{ as_of: "2026-06-01", contact: null, schedule: null, postings: null }}
      pending={false}
      onSave={onSave}
    />,
  );
  const monday = within(screen.getByRole("group", { name: "月曜" }));
  const save = screen.getByRole("button", { name: "基本情報を保存" });
  const phone = screen.getByLabelText("電話番号");
  await user.type(phone, "0312345678");
  expect(
    within(screen.getByRole("form", { name: "連絡先・営業時間" })).getByText(
      "電話番号をハイフンで区切って入力してください。",
    ),
  ).toBeVisible();
  expect(save).toBeDisabled();
  fireEvent.input(phone, { target: { value: "0901-234-5678" } });
  expect(
    within(screen.getByRole("form", { name: "連絡先・営業時間" })).getByText(
      "電話番号のハイフンの位置を確認してください。",
    ),
  ).toBeVisible();
  expect(save).toBeDisabled();
  fireEvent.input(phone, { target: { value: "090-1234-567" } });
  expect(
    within(screen.getByRole("form", { name: "連絡先・営業時間" })).getByText(
      "電話番号は国内表記で11桁です。",
    ),
  ).toBeVisible();
  expect(save).toBeDisabled();
  await user.clear(phone);
  await user.type(phone, "03-1234-5678");
  expect(phone).not.toHaveAttribute("aria-invalid", "true");
  expect(save).toBeEnabled();
  const fax = screen.getByLabelText("FAX番号");
  fireEvent.input(fax, { target: { value: "03 1234 5678" } });
  expect(fax).toHaveAttribute("aria-invalid", "true");
  expect(save).toBeDisabled();
  fireEvent.input(fax, { target: { value: "03-1234-567" } });
  expect(fax).toHaveAttribute("aria-invalid", "true");
  expect(save).toBeDisabled();
  fireEvent.input(fax, { target: { value: "031-234-5678" } });
  expect(fax).toHaveAttribute("aria-invalid", "true");
  expect(save).toBeDisabled();
  fireEvent.input(fax, { target: { value: "" } });
  const email = screen.getByLabelText("メールアドレス");
  fireEvent.input(email, { target: { value: "pharmacy@example" } });
  expect(email).toHaveAttribute("aria-invalid", "true");
  expect(save).toBeDisabled();
  fireEvent.input(email, { target: { value: "" } });

  await user.click(monday.getByRole("button", { name: "時間帯を追加" }));
  expect(monday.getByText("開始時刻を入力してください。")).toBeVisible();
  expect(monday.getByText("終了時刻を入力してください。")).toBeVisible();
  fireEvent.input(monday.getByLabelText(/開始時刻/), { target: { value: "09:00" } });
  fireEvent.input(monday.getByLabelText(/終了時刻/), { target: { value: "08:00" } });
  expect(monday.getByText("終了時刻は開始時刻より後にしてください。")).toBeVisible();
  expect(save).toBeDisabled();

  await user.click(monday.getByRole("button", { name: "終了を24:00にする" }));
  await user.click(monday.getByRole("button", { name: "時間帯を追加" }));
  // 時間帯を追加済みで開始・終了時刻は2件ずつある
  const secondStart = monday.getAllByLabelText(/開始時刻/)[1];
  const secondEnd = monday.getAllByLabelText(/終了時刻/)[1];
  if (!secondStart || !secondEnd) throw new Error("追加した時間帯の入力欄がありません");
  fireEvent.input(secondStart, { target: { value: "10:00" } });
  fireEvent.input(secondEnd, { target: { value: "11:00" } });
  expect(monday.getByText("時間帯が重複しています。")).toBeVisible();
  expect(save).toBeDisabled();
  const secondDelete = monday.getAllByRole("button", { name: "時間帯を削除" })[1];
  if (!secondDelete) throw new Error("追加した時間帯の削除ボタンがありません");
  await user.click(secondDelete);

  await user.click(save);
  expect(onSave).toHaveBeenCalledExactlyOnceWith({
    kind: "basic-operations",
    body: {
      valid_from: "2026-06-01",
      contact: { phone: "03-1234-5678", fax: null, email: null },
      schedule: {
        weekly: [{ weekday: 1, intervals: [{ start: "09:00", end: "24:00" }] }],
        exceptions: [],
        rotations: [],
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

test("再取得時に編集中のFAX番号を保持し、未編集の電話番号と営業時間を更新する", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn().mockResolvedValue(true);
  const operations = (recorded_at: string, phone: string, endTime: string): StoreOperations => {
    const revision = { valid_from: "2026-06-01", recorded_at, evidence: null, recorded_by: null };
    return {
      as_of: "2026-06-01",
      contact: { revision, data: { phone, fax: "03-1111-1112" } },
      schedule: {
        revision,
        data: { weekly: [{ weekday: 1, intervals: [{ start: "09:00", end: endTime }] }] },
      },
      postings: null,
    };
  };
  const { rerender } = render(
    <StoreOperatingHours
      operations={operations("2026-06-01T00:00:00Z", "03-1111-1111", "17:00")}
      pending={false}
      onSave={onSave}
    />,
  );
  const fax = screen.getByRole("textbox", { name: "FAX番号" });
  const end = screen.getByLabelText(/終了時刻/);
  fireEvent.input(end, { target: { value: "16:00" } });
  fireEvent.input(end, { target: { value: "17:00" } });
  await user.clear(fax);
  await user.type(fax, "03-3333-3333");
  rerender(
    <StoreOperatingHours
      operations={operations("2026-06-02T00:00:00Z", "03-2222-2222", "18:00")}
      pending={false}
      onSave={onSave}
    />,
  );
  expect(fax).toHaveValue("03-3333-3333");
  expect(screen.getByRole("textbox", { name: "電話番号" })).toHaveValue("03-2222-2222");
  expect(screen.getByLabelText(/終了時刻/)).toHaveValue("18:00");
  await user.click(screen.getByRole("button", { name: "基本情報を保存" }));
  expect(onSave).toHaveBeenCalledWith({
    kind: "basic-operations",
    body: {
      valid_from: "2026-06-01",
      contact: { phone: "03-2222-2222", fax: "03-3333-3333", email: null },
    },
  });
});

test("fetchStoreSnapshot がトップレベルの brand_name と pharmacy_name を保持する", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
    Response.json({
      as_of: "2026-03-15",
      recorded_as_of: null,
      brand_name: "さくら薬局",
      pharmacy_name: "さくら薬局 鎌倉店",
      store: {
        id: "store-1",
        corporation_id: "corp-1",
        name: "鎌倉店",
        business_status: "open",
        system_input_status: "enabled",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
        brand_name: "さくら薬局",
        pharmacy_name: "さくら薬局 鎌倉店",
      },
      location: null,
      opening_hours: null,
      facility_licenses: [],
      narcotics_retail_license: { as_of: "2026-03-15", allowed: false, license_number: null },
      insurance_designation: null,
    }),
  );

  const parsed = await fetchStoreSnapshot(
    "store-1",
    { as_of: "2026-03-15" },
    new AbortController().signal,
  );
  expect(parsed.brand_name).toBe("さくら薬局");
  expect(parsed.pharmacy_name).toBe("さくら薬局 鎌倉店");
});
