"use client";

import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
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
  const firstError = mutations.find((mutation) => mutation.error instanceof Error);
  const mutationError = firstError?.error instanceof Error ? firstError.error.message : null;
  const listError = listQuery.error instanceof Error ? listQuery.error.message : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const operationError =
    Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking = mutations.some((mutation) => mutation.isPending);

  function resetMutations() {
    for (const mutation of mutations) {
      mutation.reset();
    }
  }

  return (
    <RetentionExportWorkspace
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
  );
}
