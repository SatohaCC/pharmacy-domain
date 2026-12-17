import type { Metadata } from "next";
import { VendorStoreCreate } from "@/features/stores/StoresContainer";

export const metadata: Metadata = { title: "新規店舗登録" };

export default async function VendorCorporationStoreCreatePage({
  params,
}: {
  params: Promise<{ corporationId: string }>;
}) {
  const { corporationId } = await params;
  return <VendorStoreCreate key={corporationId} corporationId={corporationId} />;
}
