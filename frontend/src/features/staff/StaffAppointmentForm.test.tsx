import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { fetchAppointmentStores, registerAppointment } from "./api";
import { StaffAppointmentForm } from "./StaffAppointmentForm";

vi.mock("./api", () => ({
  fetchAppointmentStores: vi.fn(),
  registerAppointment: vi.fn(),
}));

it("法人内のスタッフと店舗を選び、就任条件を送り、重複理由を表示する", async () => {
  const user = userEvent.setup();
  vi.mocked(fetchAppointmentStores).mockResolvedValue([{ id: "store-1", name: "ひかり薬局" }]);
  vi.mocked(registerAppointment).mockRejectedValueOnce(
    new Error("同じスタッフの別店舗への就任期間が重複しています。"),
  );
  render(
    <StaffAppointmentForm
      tenantId="corp-1"
      staff={[
        {
          id: "staff-1",
          user_id: "user-1",
          family_name: "山田",
          given_name: "花子",
          contact: null,
          active: true,
        },
      ]}
    />,
    { wrapper: QueryProvider },
  );

  await user.click(await screen.findByRole("combobox", { name: /就任するスタッフ/ }));
  await user.click(await screen.findByRole("option", { name: "山田 花子" }));
  await user.click(screen.getByRole("combobox", { name: /就任先の店舗/ }));
  await user.click(await screen.findByRole("option", { name: "ひかり薬局" }));
  fireEvent.change(screen.getByLabelText(/就任開始日/), { target: { value: "2026-12-01" } });
  fireEvent.change(screen.getByLabelText(/在籍開始日/), { target: { value: "2025-12-01" } });
  await user.type(screen.getByLabelText(/週勤務時間/), "32.5");
  await user.click(screen.getByRole("button", { name: "就任を登録" }));

  expect(
    await screen.findByText("同じスタッフの別店舗への就任期間が重複しています。"),
  ).toBeVisible();
  expect(registerAppointment).toHaveBeenCalledWith("staff-1", {
    store_id: "store-1",
    valid_from: "2026-12-01",
    valid_to: null,
    tenure_from: "2025-12-01",
    tenure_to: null,
    weekly_hours: "32.5",
  });

  vi.mocked(registerAppointment).mockResolvedValueOnce({
    id: "appointment-1",
    recorded_at: "2026-12-01T00:00:00Z",
    recorded_by: "admin-1",
    data: {
      declaration: "unreported",
      store_id: "store-1",
      valid_from: "2026-12-01",
      valid_to: null,
      tenure_from: "2025-12-01",
      tenure_to: null,
      weekly_hours: "32.5",
    },
  });
  await user.click(screen.getByRole("button", { name: "就任を登録" }));
  expect(await screen.findByText("管理薬剤師の就任を登録しました。")).toBeVisible();
  expect(screen.getByRole("button", { name: "就任を登録" })).toBeDisabled();
});
