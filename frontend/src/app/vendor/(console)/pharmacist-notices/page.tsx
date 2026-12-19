import type { Metadata } from "next";
import { Suspense } from "react";
import { VendorPageFrame } from "@/features/auth/VendorPageFrame";
import { PharmacistNoticesContainer } from "@/features/pharmacist-notices/PharmacistNoticesContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "薬剤師異動届",
  description: "薬剤師の入退職・異動に伴う行政届出の履歴を参照します（ベンダー参照専用）。",
};

export default function VendorPharmacistNoticesPage() {
  return (
    <VendorPageFrame title="薬剤師異動届" breadcrumbs={[{ label: "薬剤師異動届" }]}>
      <Suspense fallback={<Spinner size="lg" label="薬剤師異動届出を読み込み中…" showLabel />}>
        <PharmacistNoticesContainer scope="vendor" />
      </Suspense>
    </VendorPageFrame>
  );
}
