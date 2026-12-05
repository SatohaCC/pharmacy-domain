import type { Metadata } from "next";
import { TenantManageStoresContainer } from "@/features/tenant-home/TenantManageStoresContainer";

export const metadata: Metadata = { title: "店舗管理" };

export default function TenantManageStoresPage() {
  return <TenantManageStoresContainer />;
}
