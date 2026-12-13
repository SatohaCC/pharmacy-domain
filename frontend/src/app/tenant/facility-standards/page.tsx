import type { Metadata } from "next";
import { Suspense } from "react";
import { FacilityStandardsContainer } from "@/features/facility-standards/FacilityStandardsContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "施設基準管理",
  description: "施設基準の外部実績登録、適合性評価、行政届出と受理確認を行います。",
};

export default function TenantFacilityStandardsPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="施設基準を読み込み中…" showLabel />}>
        <FacilityStandardsContainer />
      </Suspense>
    </main>
  );
}
