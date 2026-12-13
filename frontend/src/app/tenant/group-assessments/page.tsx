import type { Metadata } from "next";
import { Suspense } from "react";
import { GroupAssessmentContainer } from "@/features/group-assessments/GroupAssessmentContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "同一グループ判定",
  description: "自法人の同一グループ判定の確定と履歴、4点セット確認を行います。",
};

export default function TenantGroupAssessmentsPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="同一グループ判定を読み込み中…" showLabel />}>
        <GroupAssessmentContainer scope="tenant" />
      </Suspense>
    </main>
  );
}
