import type { Metadata } from "next";
import { Suspense } from "react";
import { VendorPageFrame } from "@/features/auth/VendorPageFrame";
import { FacilityStandardsContainer } from "@/features/facility-standards/FacilityStandardsContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "施設基準",
  description: "施設基準の適合性評価と行政届出の履歴を参照します（ベンダー参照専用）。",
};

export default function VendorFacilityStandardsPage() {
  return (
    <VendorPageFrame title="施設基準" breadcrumbs={[{ label: "施設基準" }]}>
      <Suspense fallback={<Spinner size="lg" label="施設基準を読み込み中…" showLabel />}>
        <FacilityStandardsContainer scope="vendor" />
      </Suspense>
    </VendorPageFrame>
  );
}
