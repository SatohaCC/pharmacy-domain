"use client";

import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { RequestErrorAlert } from "@/features/form-error/RequestErrorAlert";
import { useTenantStoreOptions } from "@/features/tenant-home/useTenantStoreOptions";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { RetentionExportScope } from "./api";
import { RetentionExportWorkspace } from "./RetentionExportWorkspace";
import {
  useApproveRetentionExport,
  useConfirmRetentionRestore,
  useCreateRetentionExport,
  useExportRetentionOutput,
  useHandOverRetentionOutput,
  useReceiveRetentionOutput,
  useRetentionExports,
} from "./useRetentionExports";

/** 法定保存データ出力・保管管理画面のコンテナ。 */
export function RetentionExportContainer({ scope }: { scope: RetentionExportScope }) {
  const auth = useScopeAuthGuard(scope);
  const stores = useTenantStoreOptions(auth.user?.id, scope === "tenant" && auth.ready);
  const listQuery = useRetentionExports(scope, {}, auth.ready);
  const createMutation = useCreateRetentionExport(scope);
  const approveMutation = useApproveRetentionExport(scope);
  const exportMutation = useExportRetentionOutput(scope);
  const handOverMutation = useHandOverRetentionOutput(scope);
  const receiveMutation = useReceiveRetentionOutput(scope);
  const restoreMutation = useConfirmRetentionRestore(scope);

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  if (listQuery.isLoading) {
    return <Spinner size="lg" label="法定保存出力を読み込み中…" showLabel />;
  }

  const mutations = [
    createMutation,
    approveMutation,
    exportMutation,
    handOverMutation,
    receiveMutation,
    restoreMutation,
  ];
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
        title="出力履歴を取得できませんでした"
        backHref={scope === "tenant" ? "/tenant" : "/vendor/corporations"}
      />
      <RetentionExportWorkspace
        storeOptions={scope === "tenant" ? stores.options : undefined}
        exports={listQuery.data?.items ?? []}
        isLoading={false}
        operationError={operationError}
        isWorking={isWorking}
        onCreate={(input) => {
          resetMutations();
          createMutation.mutate(input);
        }}
        onApprove={(exportId) => {
          resetMutations();
          approveMutation.mutate({ exportId });
        }}
        onExport={(exportId, idempotencyKey, recordCounts) => {
          resetMutations();
          exportMutation.mutate({ exportId, idempotencyKey, recordCounts });
        }}
        onHandOver={(exportId) => {
          resetMutations();
          handOverMutation.mutate({ exportId });
        }}
        onReceive={(exportId) => {
          resetMutations();
          receiveMutation.mutate({ exportId });
        }}
        onConfirmRestore={(exportId) => {
          resetMutations();
          restoreMutation.mutate({ exportId });
        }}
      />
    </>
  );
}
