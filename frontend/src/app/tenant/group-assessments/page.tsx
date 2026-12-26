import type { Metadata } from "next";
import { Suspense } from "react";
import { GroupAssessmentContainer } from "@/features/group-assessments/GroupAssessmentContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "同一グループ判定",
  description: "自法人の同一グループ判定の確定と履歴、4点セット確認を行います。",
};

export default function TenantGroupAssessmentsPage() {
  return (
    <TenantRouteFrame
      title="同一グループ判定"
      breadcrumbs={[{ label: "管理ホーム", href: "/tenant" }, { label: "同一グループ判定" }]}
      allowedTiers={["corporation_admin"]}
      deniedMessage="同一グループ判定は法人管理者のみ利用できます。"
    >
      <Suspense fallback={<Spinner size="lg" label="同一グループ判定を読み込み中…" showLabel />}>
        <GroupAssessmentContainer scope="tenant" />
      </Suspense>
    </TenantRouteFrame>
  );
}
