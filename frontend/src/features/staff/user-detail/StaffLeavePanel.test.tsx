import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { StaffLeavePanel } from "./StaffLeavePanel";

const mockRecords = [
  {
    id: "leave-1",
    staff_id: "staff-1",
    category: "childcare" as const,
    store_id: "store-a",
    start_date: "2025-04-01",
    end_date: "2025-09-30",
    return_date: null,
    return_store_id: null,
    recorded_at: "2025-03-20T00:00:00Z",
    recorded_by: "admin-1",
  },
  {
    id: "leave-2",
    staff_id: "staff-1",
    category: "maternity" as const,
    store_id: "store-a",
    start_date: "2024-04-01",
    end_date: "2024-09-30",
    return_date: "2024-10-01",
    return_store_id: "store-a",
    recorded_at: "2024-10-01T00:00:00Z",
    recorded_by: "admin-1",
  },
];

const mockTenure = {
  store_id: "store-a",
  pre_leave_days: 90,
  post_return_days: 100,
  combined_days: 190,
  carried_over: true,
  basis: "同一店舗へ復職したため休業前後の在籍期間を合算する。",
};

const apiMocks = vi.hoisted(() => ({
  fetchStaffLeave: vi.fn(),
  registerStaffLeave: vi.fn(),
  recordStaffReturn: vi.fn(),
  fetchStaffTenureBasis: vi.fn(),
  fetchVendorStaffLeave: vi.fn(),
  registerVendorStaffLeave: vi.fn(),
  recordVendorStaffReturn: vi.fn(),
  fetchVendorStaffTenureBasis: vi.fn(),
}));

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    fetchStaffLeave: apiMocks.fetchStaffLeave,
    registerStaffLeave: apiMocks.registerStaffLeave,
    recordStaffReturn: apiMocks.recordStaffReturn,
    fetchStaffTenureBasis: apiMocks.fetchStaffTenureBasis,
    fetchVendorStaffLeave: apiMocks.fetchVendorStaffLeave,
    registerVendorStaffLeave: apiMocks.registerVendorStaffLeave,
    recordVendorStaffReturn: apiMocks.recordVendorStaffReturn,
    fetchVendorStaffTenureBasis: apiMocks.fetchVendorStaffTenureBasis,
  };
});

const stores = [
  { id: "store-a", name: "店舗A" },
  { id: "store-b", name: "店舗B" },
];

function renderPanel(ui: React.ReactElement) {
  return render(<QueryProvider>{ui}</QueryProvider>);
}

describe("StaffLeavePanel", () => {
  it("休業・復職記録を区別して表示し、未復職には復職ボタンを出す", async () => {
    apiMocks.fetchStaffLeave.mockResolvedValue(mockRecords);
    renderPanel(<StaffLeavePanel staffId="staff-1" canEdit stores={stores} />);

    expect(await screen.findByText("産前産後休業")).toBeInTheDocument();
    expect(await screen.findByText("休業・復職記録: 2件")).toBeInTheDocument();
    expect(screen.getAllByText("育児休業")).toHaveLength(2);
    expect(screen.getByText("休業中: 1件")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "復職を記録" })).toBeInTheDocument();
  });

  it("休業を登録し、同一店舗復職の合算根拠を表示する", async () => {
    const user = userEvent.setup();
    apiMocks.fetchStaffLeave.mockResolvedValue([]);
    apiMocks.registerStaffLeave.mockResolvedValue(mockRecords[0]);
    apiMocks.fetchStaffTenureBasis.mockResolvedValue(mockTenure);

    renderPanel(<StaffLeavePanel staffId="staff-1" canEdit />);

    await waitFor(() => {
      expect(screen.getByText("登録済みの休業・復職記録はありません。")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/休業時の店舗/), "store-a");
    await user.click(screen.getByRole("button", { name: "休業を登録" }));
    await waitFor(() => {
      expect(apiMocks.registerStaffLeave).toHaveBeenCalled();
    });
    expect(
      await screen.findByText("休業を登録しました。権限・セッションは変更していません。"),
    ).toBeInTheDocument();

    await user.type(screen.getByLabelText(/対象店舗/), "store-a");
    await user.click(screen.getByRole("button", { name: "算定根拠を表示" }));
    await waitFor(() => {
      expect(apiMocks.fetchStaffTenureBasis).toHaveBeenCalled();
    });
    expect(await screen.findByText(/合算在籍期間: 190日/)).toBeInTheDocument();
    expect(screen.getByText(/同一店舗へ復職したため/)).toBeInTheDocument();
  });

  it("編集不可のときは登録フォームを出さない", async () => {
    apiMocks.fetchStaffLeave.mockResolvedValue(mockRecords);
    renderPanel(<StaffLeavePanel staffId="staff-1" canEdit={false} stores={stores} />);

    await waitFor(() => {
      expect(screen.getByText("育児休業")).toBeInTheDocument();
    });
    expect(screen.queryByRole("form", { name: "休業を登録" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "復職を記録" })).not.toBeInTheDocument();
  });
});
