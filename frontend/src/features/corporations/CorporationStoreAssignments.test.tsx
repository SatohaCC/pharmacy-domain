import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import {
  fetchVendorAssignments,
  fetchVendorStaff,
  registerVendorAssignment,
} from "@/features/staff/api";
import { fetchStores } from "@/features/stores/api";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { CorporationStoreAssignments } from "./CorporationStoreAssignments";

vi.mock("@/features/staff/api", () => ({
  fetchVendorAssignments: vi.fn(),
  fetchVendorStaff: vi.fn(),
  registerVendorAssignment: vi.fn(),
}));
vi.mock("@/features/stores/api", () => ({ fetchStores: vi.fn() }));

it("選んだ法人のスタッフと店舗で配属を登録し、開始日の配属を表示する", async () => {
  const user = userEvent.setup();
  const assignment = {
    id: "assignment-1",
    store_id: "store-1",
    category: "regular",
    role: "受付",
    recorded_at: "2026-12-02T00:00:00Z",
    recorded_by: "vendor-1",
    valid_from: "2026-12-02",
    valid_to: null,
  };
  vi.mocked(fetchVendorStaff).mockResolvedValue([
    {
      id: "staff-1",
      user_id: "user-1",
      family_name: "山田",
      given_name: "花子",
      contact: null,
      active: true,
    },
  ]);
  vi.mocked(fetchStores).mockResolvedValue({
    items: [
      {
        id: "store-1",
        corporation_id: "corp-1",
        name: "ひかり薬局",
        business_status: "open",
        system_input_status: "enabled",
        created_at: "2026-12-01",
        updated_at: "2026-12-01",
      },
    ],
    total: 1,
  });
  vi.mocked(registerVendorAssignment).mockResolvedValue(assignment);
  vi.mocked(fetchVendorAssignments).mockResolvedValue([assignment]);
  render(<CorporationStoreAssignments corporationId="corp-1" userId="vendor-1" />, {
    wrapper: QueryProvider,
  });

  await user.click(await screen.findByRole("combobox", { name: /配属するスタッフ/ }));
  await user.click(await screen.findByRole("option", { name: /山田 花子/ }));
  await user.click(await screen.findByRole("combobox", { name: /配属先の店舗/ }));
  await user.click(await screen.findByRole("option", { name: "ひかり薬局" }));
  await user.type(screen.getByLabelText(/店舗での担当役割/), "受付");
  fireEvent.change(screen.getByLabelText(/配属開始日/), { target: { value: "2026-12-02" } });
  await user.click(screen.getByRole("button", { name: "配属を登録" }));

  expect(await screen.findByText("店舗配属を登録しました。")).toBeVisible();
  expect(await screen.findByRole("listitem")).toHaveTextContent(/ひかり薬局 受付.*2026-12-02/);
  expect(fetchVendorStaff).toHaveBeenCalledWith("corp-1", expect.any(AbortSignal));
  expect(fetchStores).toHaveBeenCalledWith("", expect.any(AbortSignal), "corp-1");
  expect(registerVendorAssignment).toHaveBeenCalledWith("corp-1", "staff-1", {
    kind: "assignment",
    store_id: "store-1",
    category: "regular",
    role: "受付",
    valid_from: "2026-12-02",
    valid_to: null,
  });
  expect(fetchVendorAssignments).toHaveBeenCalledWith(
    "corp-1",
    "staff-1",
    "2026-12-02",
    expect.any(AbortSignal),
  );
});
