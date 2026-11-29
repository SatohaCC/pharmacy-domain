import type { Metadata } from "next";
import { VendorStoresList } from "@/features/stores/StoresContainer";

export const metadata: Metadata = { title: "店舗管理" };

export default function VendorStoresPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <VendorStoresList />
    </main>
  );
}
