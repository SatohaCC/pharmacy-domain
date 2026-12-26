"use client";

import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { RequestErrorAlert } from "@/features/form-error/RequestErrorAlert";
import { useTenantStoreOptions } from "@/features/tenant-home/useTenantStoreOptions";
import { Alert } from "@/shared/ui/alert/Alert";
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
  const stores = useTenantStoreOptions(auth.user?.id, scope === "tenant" && auth.ready);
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

  return (
    <>
      {scope === "tenant" && stores.errorMessage && (
        <Alert tone="error" role="alert">
          店舗一覧を取得できませんでした。{stores.errorMessage}
        </Alert>
      )}
      <RequestErrorAlert
        error={assessmentsQuery.error}
        title="判定履歴を取得できませんでした"
        backHref={scope === "tenant" ? "/tenant" : "/vendor/corporations"}
      />
      <GroupAssessmentWorkspace
        storeOptions={scope === "tenant" ? stores.options : undefined}
        assessments={assessmentsQuery.data?.items ?? []}
        isLoading={false}
        confirmError={confirmMutation.error}
        fourPoint={fourPointQuery.data ?? null}
        fourPointError={fourPointQuery.error}
        isConfirming={confirmMutation.isPending}
        onConfirm={(input) => {
          confirmMutation.reset();
          confirmMutation.mutate(input);
        }}
        onSearchFourPoint={(storeId, asOf) => setFourPointKey({ storeId, asOf })}
      />
    </>
  );
}
