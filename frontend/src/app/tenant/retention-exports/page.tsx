import type { Metadata } from "next";
import { Suspense } from "react";
import { RetentionExportContainer } from "@/features/retention-exports/RetentionExportContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "法定保存データ出力",
  description: "自法人の法定保存データ出力の承認・出力・引渡し・受領・復元確認を行います。",
};

export default function TenantRetentionExportsPage() {
  return (
    <TenantRouteFrame
      title="法定保存データ出力"
      breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "法定保存出力" }]}
      allowedTiers={["corporation_admin"]}
      deniedMessage="法定保存データ出力は法人管理者のみ利用できます。"
    >
      <Suspense fallback={<Spinner size="lg" label="法定保存出力を読み込み中…" showLabel />}>
        <RetentionExportContainer scope="tenant" />
      </Suspense>
    </TenantRouteFrame>
  );
}
