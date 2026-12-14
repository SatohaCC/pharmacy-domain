"use client";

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
  const listQuery = useRetentionExports(scope, {}, true);
  const createMutation = useCreateRetentionExport(scope);
  const approveMutation = useApproveRetentionExport(scope);
  const exportMutation = useExportRetentionOutput(scope);
  const handOverMutation = useHandOverRetentionOutput(scope);
  const receiveMutation = useReceiveRetentionOutput(scope);
  const restoreMutation = useConfirmRetentionRestore(scope);

  if (listQuery.isLoading) {
    return <Spinner size="lg" label="法定保存出力を読み込み中…" showLabel />;
  }

  const firstError = [
    createMutation,
    approveMutation,
    exportMutation,
    handOverMutation,
    receiveMutation,
    restoreMutation,
  ].find((mutation) => mutation.error instanceof Error);
  const isWorking =
    createMutation.isPending ||
    approveMutation.isPending ||
    exportMutation.isPending ||
    handOverMutation.isPending ||
    receiveMutation.isPending ||
    restoreMutation.isPending;

  return (
    <RetentionExportWorkspace
      exports={listQuery.data?.items ?? []}
      isLoading={false}
      operationError={firstError?.error instanceof Error ? firstError.error.message : null}
      isWorking={isWorking}
      onCreate={(input) => createMutation.mutate(input)}
      onApprove={(exportId) => approveMutation.mutate({ exportId })}
      onExport={(exportId, idempotencyKey, recordCounts) =>
        exportMutation.mutate({ exportId, idempotencyKey, recordCounts })
      }
      onHandOver={(exportId) => handOverMutation.mutate({ exportId })}
      onReceive={(exportId) => receiveMutation.mutate({ exportId })}
      onConfirmRestore={(exportId) => restoreMutation.mutate({ exportId })}
    />
  );
}
