import type { Metadata } from "next";
import { StoreSettingsContainer } from "@/features/tenant-home/StoreSettingsContainer";

export const metadata: Metadata = { title: "店舗設定" };

export default async function TenantStoreSettingsPage({
  params,
}: PageProps<"/tenant/stores/[storeId]/settings">) {
  const { storeId } = await params;
  return <StoreSettingsContainer storeId={storeId} />;
}
