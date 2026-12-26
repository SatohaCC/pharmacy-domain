import type { Metadata } from "next";
import { Suspense } from "react";
import { FacilityStandardsContainer } from "@/features/facility-standards/FacilityStandardsContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "施設基準管理",
  description: "施設基準の外部実績登録、適合性評価、行政届出と受理確認を行います。",
};

export default function TenantFacilityStandardsPage() {
  return (
    <TenantRouteFrame
      title="施設基準管理"
      breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "施設基準" }]}
      allowedTiers={["corporation_admin", "corporation_viewer", "store_admin"]}
      deniedMessage="施設基準管理は法人管理者・法人一般者・店舗管理者のみ利用できます。"
    >
      <Suspense fallback={<Spinner size="lg" label="施設基準を読み込み中…" showLabel />}>
        <FacilityStandardsContainer />
      </Suspense>
    </TenantRouteFrame>
  );
}
