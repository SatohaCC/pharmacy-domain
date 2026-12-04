import type { Metadata } from "next";
import { TenantStoreListContainer } from "@/features/tenant-home/TenantStoreListContainer";

export const metadata: Metadata = { title: "店舗一覧" };

export default function TenantStoreListPage() {
  return <TenantStoreListContainer />;
}
