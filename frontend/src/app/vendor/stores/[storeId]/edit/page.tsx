import type { Metadata } from "next";
import { VendorStoreEdit } from "@/features/stores/StoresContainer";

export const metadata: Metadata = { title: "店舗の編集" };

export default async function VendorStoreEditPage({
  params,
}: PageProps<"/vendor/stores/[storeId]/edit">) {
  const { storeId } = await params;
  return (
    <main id="main-content" tabIndex={-1}>
      <VendorStoreEdit id={storeId} />
    </main>
  );
}
