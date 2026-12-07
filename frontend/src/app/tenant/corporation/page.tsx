import type { Metadata } from "next";
import { TenantCorporationContainer } from "@/features/tenant-home/TenantCorporationContainer";

export const metadata: Metadata = { title: "自法人情報・法人間関係" };

export default function TenantCorporationPage() {
  return <TenantCorporationContainer />;
}
