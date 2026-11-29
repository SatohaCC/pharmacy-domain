import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { StoreCreateForm, StoreEditForm } from "./StoreForms";

test("営業中の編集では許可された遷移だけを送信する", async () => {
  const user = userEvent.setup();
  const save = vi.fn();
  render(
    <StoreEditForm
      store={{
        id: "store-1",
        name: "ひかり薬局",
        corporation_id: "operator-1",
        business_status: "open",
        system_input_status: "enabled",
        created_at: "2025-01-01T00:00:00Z",
        updated_at: "2025-01-01T00:00:00Z",
      }}
      location={null}
      brand={null}
      corporations={[{ value: "operator-1", label: "ひかり薬局開設者" }]}
      pending={false}
      onSave={save}
    />,
  );
  const form = screen.getByRole("form", { name: "店舗設定" });
  const status = within(form).getByRole("radiogroup", { name: "営業状態" });
  expect(within(status).getAllByRole("radio")).toHaveLength(3);
  expect(within(status).getByRole("radio", { name: "営業中" })).toBeChecked();
  await user.click(within(status).getByRole("radio", { name: "休止中" }));
  await user.click(within(form).getByRole("radio", { name: "参照のみ" }));
  await user.click(within(form).getByRole("button", { name: "店舗設定を保存" }));

  expect(save).toHaveBeenCalledWith({
    kind: "settings",
    body: { business_status: "suspended", system_input_status: "read_only" },
  });
});

test("解散済み法人では当時の営業状態と登録日を指定して店舗を登録できる", async () => {
  const user = userEvent.setup();
  const onCreate = vi.fn();
  render(
    <StoreCreateForm
      corporation={{ id: "corp-1", name: "さくら薬局", status: "dissolved" }}
      brands={[{ value: "brand-1", label: "さくら薬局" }]}
      pending={false}
      error={null}
      onCreate={onCreate}
    />,
  );

  await user.type(screen.getByRole("textbox", { name: "店舗名" }), "さくら薬局 駅前店");
  await user.click(screen.getByRole("combobox", { name: "屋号" }));
  await user.click(screen.getByRole("option", { name: "さくら薬局" }));
  expect(screen.queryByRole("radio", { name: "開設準備" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("radio", { name: "閉店" }));
  const registrationDate = screen.getByLabelText("登録日");
  expect(registrationDate).not.toBeVisible();
  await user.click(screen.getByText("日付を指定（省略時は当日）"));
  fireEvent.change(registrationDate, { target: { value: "2025-02-01" } });
  await user.click(screen.getByRole("button", { name: "店舗を登録" }));

  expect(onCreate).toHaveBeenCalledWith({
    corporation_id: "corp-1",
    brand_id: "brand-1",
    name: "さくら薬局 駅前店",
    business_status: "closed",
    effective_from: "2025-02-01",
  });
});
