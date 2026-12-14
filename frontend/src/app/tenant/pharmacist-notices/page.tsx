import type { Metadata } from "next";
import { Suspense } from "react";
import { PharmacistNoticesContainer } from "@/features/pharmacist-notices/PharmacistNoticesContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "薬剤師異動届出追跡",
  description: "薬剤師の入退職・異動に伴う行政届出を提出先ごとに追跡します。",
};

export default function TenantPharmacistNoticesPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="薬剤師異動届出を読み込み中…" showLabel />}>
        <PharmacistNoticesContainer />
      </Suspense>
    </main>
  );
}
