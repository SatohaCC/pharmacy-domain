import type { Metadata } from "next";
import { StaffWorkspace } from "@/features/staff/StaffWorkspace";

export const metadata: Metadata = { title: "スタッフ管理" };

export default function TenantStaffPage() {
  return <StaffWorkspace />;
}
