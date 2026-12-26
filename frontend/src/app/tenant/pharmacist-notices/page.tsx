import type { Metadata } from "next";
import { Suspense } from "react";
import { PharmacistNoticesContainer } from "@/features/pharmacist-notices/PharmacistNoticesContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "薬剤師異動届出追跡",
  description: "薬剤師の入退職・異動に伴う行政届出を提出先ごとに追跡します。",
};

export default function TenantPharmacistNoticesPage() {
  return (
    <TenantRouteFrame
      title="薬剤師異動届出追跡"
      breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "薬剤師異動届" }]}
      allowedTiers={["corporation_admin", "corporation_viewer", "store_admin"]}
      deniedMessage="薬剤師異動届出追跡は法人管理者・法人一般者・店舗管理者のみ利用できます。"
    >
      <Suspense fallback={<Spinner size="lg" label="薬剤師異動届出を読み込み中…" showLabel />}>
        <PharmacistNoticesContainer />
      </Suspense>
    </TenantRouteFrame>
  );
}
