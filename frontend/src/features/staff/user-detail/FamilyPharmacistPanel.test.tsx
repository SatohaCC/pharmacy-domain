import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { FamilyPharmacistPanel } from "./FamilyPharmacistPanel";

const mockAssessment = {
  id: "assessment-1",
  staff_id: "staff-1",
  store_id: "store-a",
  as_of: "2025-10-01",
  weekly_hours: "40",
  store_tenure_start: "2025-01-01",
  experience_years: "3",
  certified_pharmacist_verified: true,
  community_activity_verified: true,
  full_time_average_tenure_years: "0.75",
  managing_pharmacist_tenure_years: "0",
  person_missing: [],
  store_missing: ["full_time_average_tenure", "managing_pharmacist_tenure"],
  unverified_evidence_ids: ["evidence-unverified-1"],
  tenure_basis: "同一店舗へ復職したため休業前後の在籍期間を合算する。",
  finalized: false,
  recorded_at: "2025-10-02T00:00:00Z",
  recorded_by: "admin-1",
};

const apiMocks = vi.hoisted(() => ({
  fetchFamilyPharmacistAssessments: vi.fn(),
  assessFamilyPharmacist: vi.fn(),
  finalizeFamilyPharmacistAssessment: vi.fn(),
  assessFamilyPharmacistAsStoreAdmin: vi.fn(),
  finalizeFamilyPharmacistAssessmentAsStoreAdmin: vi.fn(),
  fetchVendorFamilyPharmacistAssessments: vi.fn(),
}));

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    fetchFamilyPharmacistAssessments: apiMocks.fetchFamilyPharmacistAssessments,
    assessFamilyPharmacist: apiMocks.assessFamilyPharmacist,
    finalizeFamilyPharmacistAssessment: apiMocks.finalizeFamilyPharmacistAssessment,
    assessFamilyPharmacistAsStoreAdmin: apiMocks.assessFamilyPharmacistAsStoreAdmin,
    finalizeFamilyPharmacistAssessmentAsStoreAdmin:
      apiMocks.finalizeFamilyPharmacistAssessmentAsStoreAdmin,
    fetchVendorFamilyPharmacistAssessments: apiMocks.fetchVendorFamilyPharmacistAssessments,
  };
});

const stores = [
  { id: "store-a", name: "店舗A" },
  { id: "store-b", name: "店舗B" },
];

function renderPanel(ui: React.ReactElement) {
  return render(<QueryProvider>{ui}</QueryProvider>);
}

describe("FamilyPharmacistPanel", () => {
  it("本人・店舗・未確認根拠を分けて表示する", async () => {
    apiMocks.fetchFamilyPharmacistAssessments.mockResolvedValue([mockAssessment]);
    renderPanel(<FamilyPharmacistPanel staffId="staff-1" assessMode="admin" stores={stores} />);

    expect(await screen.findByText("かかりつけ薬剤師要件評価")).toBeInTheDocument();
    expect(await screen.findByText("evidence-unverified-1")).toBeInTheDocument();
    const headings = screen.getAllByText((_, element) => element?.tagName === "H5");
    const headingLabels = headings.map((element) => element.textContent ?? "");
    expect(headingLabels.some((label) => label.includes("本人要件"))).toBe(true);
    expect(headingLabels.some((label) => label.includes("店舗要件"))).toBe(true);
    expect(headingLabels.some((label) => label.includes("未確認根拠"))).toBe(true);
    expect(screen.getByText(/同一店舗へ復職したため/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "確定する" })).toBeInTheDocument();
  });

  it("評価を実行し、確定操作を受け付ける", async () => {
    const user = userEvent.setup();
    apiMocks.fetchFamilyPharmacistAssessments.mockResolvedValue([]);
    apiMocks.assessFamilyPharmacist.mockResolvedValue(mockAssessment);
    apiMocks.finalizeFamilyPharmacistAssessment.mockResolvedValue({
      ...mockAssessment,
      finalized: true,
      person_missing: [],
      store_missing: [],
      unverified_evidence_ids: [],
    });

    renderPanel(<FamilyPharmacistPanel staffId="staff-1" assessMode="admin" stores={stores} />);

    await waitFor(() => {
      expect(screen.getByText("登録済みの要件評価はありません。")).toBeInTheDocument();
    });

    await user.click(screen.getByLabelText("対象店舗"));
    await user.click(screen.getByRole("option", { name: "店舗A" }));
    await user.click(screen.getByRole("button", { name: "評価を実行" }));
    await waitFor(() => {
      expect(apiMocks.assessFamilyPharmacist).toHaveBeenCalled();
    });
    expect(await screen.findByText("要件を評価しました。")).toBeInTheDocument();
  });

  it("参照専用では評価フォームと確定ボタンを出さない", async () => {
    apiMocks.fetchVendorFamilyPharmacistAssessments.mockResolvedValue([mockAssessment]);
    renderPanel(
      <FamilyPharmacistPanel
        staffId="staff-1"
        corporationId="corp-a"
        assessMode="readonly"
        stores={stores}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("evidence-unverified-1")).toBeInTheDocument();
    });
    expect(screen.queryByRole("form", { name: "要件を評価" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "確定する" })).not.toBeInTheDocument();
  });
});
