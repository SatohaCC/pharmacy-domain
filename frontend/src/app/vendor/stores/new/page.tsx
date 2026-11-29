import type { Metadata } from "next";
import { VendorStoreCreate } from "@/features/stores/StoresContainer";

export const metadata: Metadata = { title: "新規店舗登録" };

export default function VendorStoreCreatePage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <VendorStoreCreate />
    </main>
  );
}
