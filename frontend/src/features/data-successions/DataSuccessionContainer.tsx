"use client";

import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { RequestErrorAlert } from "@/features/form-error/RequestErrorAlert";
import { useTenantStoreOptions } from "@/features/tenant-home/useTenantStoreOptions";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { DataSuccessionScope } from "./api";
import { DataSuccessionWorkspace } from "./DataSuccessionWorkspace";
import {
  useApproveSuccession,
  useExecuteSuccession,
  useInitiateSuccession,
  useRecordSuccessionCopy,
  useRetroactiveCheck,
  useSuccession,
  useSuccessions,
} from "./useDataSuccessions";

/** データ承継画面のコンテナ。 */
export function DataSuccessionContainer({ scope }: { scope: DataSuccessionScope }) {
  const auth = useScopeAuthGuard(scope);
  const stores = useTenantStoreOptions(auth.user?.id, scope === "tenant" && auth.ready);
  const listQuery = useSuccessions(scope, {}, auth.ready);
  const initiateMutation = useInitiateSuccession(scope);
  const approveMutation = useApproveSuccession(scope);
  const executeMutation = useExecuteSuccession(scope);
  const copyMutation = useRecordSuccessionCopy(scope);
  const [retroactiveKey, setRetroactiveKey] = useState<{
    successionId: string;
    recordDate: string;
  } | null>(null);
  const retroactiveQuery = useRetroactiveCheck(
    scope,
    retroactiveKey?.successionId ?? "",
    retroactiveKey?.recordDate ?? "",
    true,
    auth.ready && retroactiveKey !== null,
  );
  const retroactiveTargetQuery = useSuccession(
    scope,
    retroactiveKey?.successionId ?? "",
    auth.ready && retroactiveKey !== null,
  );

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  if (listQuery.isLoading) {
    return <Spinner size="lg" label="データ承継を読み込み中…" showLabel />;
  }

  const mutations = [initiateMutation, approveMutation, executeMutation, copyMutation];
  const operationError = mutations.find((mutation) => mutation.error)?.error ?? null;
  const isWorking = mutations.some((mutation) => mutation.isPending);

  function resetMutations() {
    for (const mutation of mutations) {
      mutation.reset();
    }
  }

  return (
    <>
      {scope === "tenant" && stores.errorMessage && (
        <Alert tone="error" role="alert">
          店舗一覧を取得できませんでした。{stores.errorMessage}
        </Alert>
      )}
      <RequestErrorAlert
        error={listQuery.error}
        title="承継履歴を取得できませんでした"
        backHref={scope === "tenant" ? "/tenant" : "/vendor/corporations"}
      />
      <DataSuccessionWorkspace
        storeOptions={scope === "tenant" ? stores.options : undefined}
        successions={listQuery.data?.items ?? []}
        isLoading={false}
        operationError={operationError}
        retroactiveAllowed={retroactiveQuery.data ? retroactiveQuery.data.allowed : null}
        retroactiveError={retroactiveQuery.error ?? retroactiveTargetQuery.error}
        retroactiveSuccession={retroactiveTargetQuery.data ?? null}
        isWorking={isWorking}
        onInitiate={(input) => {
          resetMutations();
          initiateMutation.mutate(input);
        }}
        onApprove={(successionId) => {
          resetMutations();
          approveMutation.mutate({ successionId });
        }}
        onExecute={(successionId, idempotencyKey) => {
          resetMutations();
          executeMutation.mutate({ successionId, idempotencyKey });
        }}
        onRecordCopy={(successionId, sourceStoreId, targetStoreId) => {
          resetMutations();
          copyMutation.mutate({ successionId, sourceStoreId, targetStoreId });
        }}
        onCheckRetroactive={(successionId, recordDate, confirmed) => {
          if (confirmed) {
            setRetroactiveKey({ successionId, recordDate });
          }
        }}
      />
    </>
  );
}
