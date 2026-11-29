import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { StoreEditForm } from "./StoreForms";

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
      error={null}
      saved={false}
      onSave={save}
    />,
  );
  const form = screen.getByRole("form", { name: "営業状態" });

  await user.click(within(form).getByRole("combobox", { name: "変更後の営業状態" }));
  expect(screen.getAllByRole("option").map((option) => option.textContent?.trim())).toEqual([
    "休止中",
    "閉店",
  ]);
  await user.click(screen.getByRole("option", { name: "休止中" }));
  await user.click(within(form).getByRole("button", { name: "営業状態を変更" }));

  expect(save).toHaveBeenCalledWith({
    kind: "business-status",
    body: { business_status: "suspended" },
  });
});
