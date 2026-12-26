import type { Metadata } from "next";
import { Suspense } from "react";
import { PharmacyRecognitionsContainer } from "@/features/pharmacy-recognitions/PharmacyRecognitionsContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "薬局認定登録",
  description:
    "地域連携薬局・専門医療機関連携薬局・健康増進支援薬局等の薬局認定を登録・更新申請・認定確認します。",
};

export default function TenantPharmacyRecognitionsPage() {
  return (
    <TenantRouteFrame
      title="薬局認定登録"
      breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "薬局認定" }]}
      allowedTiers={["corporation_admin", "corporation_viewer", "store_admin"]}
      deniedMessage="薬局認定登録は法人管理者・法人一般者・店舗管理者のみ利用できます。"
    >
      <Suspense fallback={<Spinner size="lg" label="薬局認定を読み込み中…" showLabel />}>
        <PharmacyRecognitionsContainer />
      </Suspense>
    </TenantRouteFrame>
  );
}
