"use client";

import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { GroupAssessmentScope } from "./api";
import { GroupAssessmentWorkspace } from "./GroupAssessmentWorkspace";
import {
  useConfirmGroupAssessment,
  useFourPointSet,
  useGroupAssessments,
} from "./useGroupAssessments";

/** 同一グループ判定画面のコンテナ。 */
export function GroupAssessmentContainer({ scope }: { scope: GroupAssessmentScope }) {
  const auth = useScopeAuthGuard(scope);
  const assessmentsQuery = useGroupAssessments(scope, {}, auth.ready);
  const confirmMutation = useConfirmGroupAssessment(scope);
  const [fourPointKey, setFourPointKey] = useState<{ storeId: string; asOf: string } | null>(null);
  const fourPointQuery = useFourPointSet(
    scope,
    fourPointKey?.storeId ?? "",
    fourPointKey?.asOf ?? "",
    auth.ready && fourPointKey !== null,
  );

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  if (assessmentsQuery.isLoading) {
    return <Spinner size="lg" label="同一グループ判定を読み込み中…" showLabel />;
  }

  const mutationError =
    confirmMutation.error instanceof Error ? confirmMutation.error.message : null;
  const listError = assessmentsQuery.error instanceof Error ? assessmentsQuery.error.message : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const confirmError =
    Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;

  return (
    <GroupAssessmentWorkspace
      assessments={assessmentsQuery.data?.items ?? []}
      isLoading={false}
      confirmError={confirmError}
      fourPoint={fourPointQuery.data ?? null}
      fourPointError={fourPointQuery.error instanceof Error ? fourPointQuery.error.message : null}
      isConfirming={confirmMutation.isPending}
      onConfirm={(input) => {
        confirmMutation.reset();
        confirmMutation.mutate(input);
      }}
      onSearchFourPoint={(storeId, asOf) => setFourPointKey({ storeId, asOf })}
    />
  );
}
