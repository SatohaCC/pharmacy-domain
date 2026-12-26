import type { Metadata } from "next";
import { Suspense } from "react";
import { PeriodicReportsContainer } from "@/features/periodic-reports/PeriodicReportsContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "定期行政報告管理",
  description: "定期行政報告の提出・受理・差戻しと医療安全点検の記録・参照を行います。",
};

export default function TenantPeriodicReportsPage() {
  return (
    <TenantRouteFrame
      title="定期行政報告管理"
      breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "定期報告" }]}
      allowedTiers={["corporation_admin", "corporation_viewer", "store_admin"]}
      deniedMessage="定期行政報告管理は法人管理者・法人一般者・店舗管理者のみ利用できます。"
    >
      <Suspense fallback={<Spinner size="lg" label="定期行政報告を読み込み中…" showLabel />}>
        <PeriodicReportsContainer />
      </Suspense>
    </TenantRouteFrame>
  );
}
