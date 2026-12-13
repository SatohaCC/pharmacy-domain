import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/shared/lib/query/QueryProvider";
import { ProfessionalDevelopmentPanel } from "./ProfessionalDevelopmentPanel";

const mockRecords = [
  {
    id: "pd-1",
    staff_id: "staff-1",
    category: "certification_renewal" as const,
    title: "認定薬剤師更新",
    organizer: "研修認証機構",
    occurred_on: "2026-04-01",
    valid_from: "2026-04-01",
    valid_to: "2029-04-01",
    evaluation_framework: "かかりつけ薬剤師",
    evidence_reference: "CERT-001",
    verification_status: "verified" as const,
    verified_by: "admin-1",
    verified_at: "2026-04-02T00:00:00Z",
    verification_note: null,
    recorded_at: "2026-04-01T00:00:00Z",
    recorded_by: "staff-1",
  },
  {
    id: "pd-2",
    staff_id: "staff-1",
    category: "community_activity" as const,
    title: "地域健康教室",
    organizer: "市区町村薬剤師会",
    occurred_on: "2026-04-10",
    valid_from: "2026-04-10",
    valid_to: null,
    evaluation_framework: "地域支援体制加算",
    evidence_reference: null,
    verification_status: "unverified" as const,
    verified_by: null,
    verified_at: null,
    verification_note: null,
    recorded_at: "2026-04-10T00:00:00Z",
    recorded_by: "staff-1",
  },
];

const apiMocks = vi.hoisted(() => ({
  fetchMyProfessionalDevelopment: vi.fn(),
  registerMyProfessionalDevelopment: vi.fn(),
  fetchStaffProfessionalDevelopment: vi.fn(),
  registerStaffProfessionalDevelopment: vi.fn(),
  verifyStaffProfessionalDevelopment: vi.fn(),
}));

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return {
    ...actual,
    fetchMyProfessionalDevelopment: apiMocks.fetchMyProfessionalDevelopment,
    registerMyProfessionalDevelopment: apiMocks.registerMyProfessionalDevelopment,
    fetchStaffProfessionalDevelopment: apiMocks.fetchStaffProfessionalDevelopment,
    registerStaffProfessionalDevelopment: apiMocks.registerStaffProfessionalDevelopment,
    verifyStaffProfessionalDevelopment: apiMocks.verifyStaffProfessionalDevelopment,
  };
});

function renderPanel(ui: React.ReactElement) {
  return render(<QueryProvider>{ui}</QueryProvider>);
}

describe("ProfessionalDevelopmentPanel", () => {
  it("種別・有効期間・確認状態を区別して表示し、本人モードでは承認ボタンを出さない", async () => {
    apiMocks.fetchMyProfessionalDevelopment.mockResolvedValue(mockRecords);
    renderPanel(<ProfessionalDevelopmentPanel mode="self" />);

    await waitFor(() => {
      expect(screen.getByText("認定薬剤師更新")).toBeInTheDocument();
    });
    expect(screen.getByText("地域健康教室")).toBeInTheDocument();
    expect(screen.getByText("確認済み集計対象: 1件")).toBeInTheDocument();
    expect(screen.getByText("根拠未確認（集計外）: 1件")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "確認済みにする" })).not.toBeInTheDocument();
  });

  it("管理者モードでは新規登録し、証憑ありレコードを確認済みにできる", async () => {
    const user = userEvent.setup();
    apiMocks.fetchStaffProfessionalDevelopment.mockResolvedValue([
      {
        ...mockRecords[1],
        evidence_reference: "ACT-2026-99",
      },
    ]);
    apiMocks.verifyStaffProfessionalDevelopment.mockResolvedValue({
      ...mockRecords[1],
      evidence_reference: "ACT-2026-99",
      verification_status: "verified",
    });

    renderPanel(<ProfessionalDevelopmentPanel mode="staff_manage" staffId="staff-1" />);

    const verifyButton = await screen.findByRole("button", { name: "確認済みにする" });
    await user.click(verifyButton);

    await waitFor(() => {
      expect(apiMocks.verifyStaffProfessionalDevelopment).toHaveBeenCalledWith("staff-1", "pd-2", {
        verification_status: "verified",
        verification_note: null,
      });
    });
  });
});
