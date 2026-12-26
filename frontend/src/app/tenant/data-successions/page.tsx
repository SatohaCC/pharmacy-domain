import type { Metadata } from "next";
import { Suspense } from "react";
import { DataSuccessionContainer } from "@/features/data-successions/DataSuccessionContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "データ承継",
  description: "自法人のデータ承継の下書き・承認・実行と照合結果を確認します。",
};

export default function TenantDataSuccessionsPage() {
  return (
    <TenantRouteFrame
      title="データ承継"
      breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "データ承継" }]}
      allowedTiers={["corporation_admin"]}
      deniedMessage="データ承継は法人管理者のみ利用できます。"
    >
      <Suspense fallback={<Spinner size="lg" label="データ承継を読み込み中…" showLabel />}>
        <DataSuccessionContainer scope="tenant" />
      </Suspense>
    </TenantRouteFrame>
  );
}
