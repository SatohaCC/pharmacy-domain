import type { Metadata } from "next";
import { Suspense } from "react";
import { VendorPageFrame } from "@/features/auth/VendorPageFrame";
import { PeriodicReportsContainer } from "@/features/periodic-reports/PeriodicReportsContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "定期報告",
  description: "定期行政報告と医療安全点検の履歴を参照します（ベンダー参照専用）。",
};

export default function VendorPeriodicReportsPage() {
  return (
    <VendorPageFrame title="定期報告" breadcrumbs={[{ label: "定期報告" }]}>
      <Suspense fallback={<Spinner size="lg" label="定期行政報告を読み込み中…" showLabel />}>
        <PeriodicReportsContainer scope="vendor" />
      </Suspense>
    </VendorPageFrame>
  );
}
