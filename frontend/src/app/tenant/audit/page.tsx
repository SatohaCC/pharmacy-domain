import type { Metadata } from "next";
import { TenantAuditContainer } from "@/features/tenant-home/TenantAuditContainer";

export const metadata: Metadata = { title: "監査・不審アクセス" };

export default function TenantAuditPage() {
  return <TenantAuditContainer />;
}
