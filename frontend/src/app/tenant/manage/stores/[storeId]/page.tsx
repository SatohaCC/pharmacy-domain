import type { Metadata } from "next";
import { TenantManageStoreDetailContainer } from "@/features/tenant-home/TenantManageStoreDetailContainer";

export const metadata: Metadata = { title: "店舗管理詳細" };

export default async function TenantManageStoreDetailPage({
  params,
}: {
  params: Promise<{ storeId: string }>;
}) {
  const { storeId } = await params;
  return <TenantManageStoreDetailContainer storeId={storeId} />;
}
