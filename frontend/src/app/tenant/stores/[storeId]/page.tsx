import type { Metadata } from "next";
import { TenantStoreDetailContainer } from "@/features/tenant-home/TenantStoreDetailContainer";

export const metadata: Metadata = { title: "店舗画面" };

export default async function TenantStoreDetailPage({
  params,
}: PageProps<"/tenant/stores/[storeId]">) {
  const { storeId } = await params;
  return <TenantStoreDetailContainer storeId={storeId} />;
}
