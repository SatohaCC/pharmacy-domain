import type { Metadata } from "next";
import { Suspense } from "react";
import { PeriodicReportsContainer } from "@/features/periodic-reports/PeriodicReportsContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "定期行政報告管理",
  description: "定期行政報告の提出・受理・差戻しと医療安全点検の記録・参照を行います。",
};

export default function TenantPeriodicReportsPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="定期行政報告を読み込み中…" showLabel />}>
        <PeriodicReportsContainer />
      </Suspense>
    </main>
  );
}
